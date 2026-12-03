from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app as finance

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
finance.Base.metadata.create_all(engine)

def override_db():
    db = TestingSession()
    try: yield db
    finally: db.close()

finance.app.dependency_overrides[finance.get_db] = override_db
client = TestClient(finance.app)

def setup_function():
    finance.Base.metadata.drop_all(engine)
    finance.Base.metadata.create_all(engine)

def test_account_transaction_balance_and_edit():
    a = client.post('/api/accounts', json={'name':'Main','currency':'LKR','opening_balance':'1000'}).json()
    c = client.post('/api/categories', json={'name':'Food','kind':'expense'}).json()
    t = client.post('/api/transactions', json={'kind':'expense','amount':'125.50','currency':'LKR','occurred_on':date.today().isoformat(),'description':'Lunch','account_id':a['id'],'category_id':c['id'],'tags':['work'],'occurred_time':'08:35'})
    assert t.status_code == 201, t.text
    assert t.json()['amount'] == '125.50'
    assert t.json()['occurred_time'] == '08:35'
    assert client.get('/api/accounts').json()[0]['balance'] == '874.50'
    updated = client.put('/api/transactions/1', json={'kind':'expense','amount':'100','currency':'LKR','occurred_on':date.today().isoformat(),'description':'Lunch edited','occurred_time':'09:45','account_id':a['id'],'category_id':c['id'],'tags':['work']})
    assert updated.status_code == 200
    assert updated.json()['occurred_time'] == '09:45'
    assert client.get('/api/accounts').json()[0]['balance'] == '900.00'

def test_transfer_keeps_each_currency_and_does_not_create_income():
    a = client.post('/api/accounts', json={'name':'LKR Bank','currency':'LKR','opening_balance':'10000'}).json()
    b = client.post('/api/accounts', json={'name':'USD Wallet','currency':'USD','opening_balance':'0'}).json()
    r = client.post('/api/transfers', json={'source_account_id':a['id'],'destination_account_id':b['id'],'source_amount':'3000','destination_amount':'10','occurred_on':date.today().isoformat(),'description':'Currency exchange','occurred_time':'14:20'})
    assert r.status_code == 201, r.text
    assert r.json()['occurred_time'] == '14:20'
    accounts = {x['name']:x for x in client.get('/api/accounts').json()}
    assert accounts['LKR Bank']['balance'] == '7000.00'
    assert accounts['USD Wallet']['balance'] == '10.00'
    assert client.get('/api/reports/summary').json()['by_currency'] == []

def test_transfer_same_account_rejected():
    a = client.post('/api/accounts', json={'name':'Main','currency':'LKR','opening_balance':'1000'}).json()
    r = client.post('/api/transfers', json={'source_account_id':a['id'],'destination_account_id':a['id'],'source_amount':'10','occurred_on':date.today().isoformat()})
    assert r.status_code == 422

def test_transaction_currency_must_match_account():
    a = client.post('/api/accounts', json={'name':'Main','currency':'LKR','opening_balance':'1000'}).json()
    r = client.post('/api/transactions', json={'kind':'income','amount':'10','currency':'USD','occurred_on':date.today().isoformat(),'account_id':a['id']})
    assert r.status_code == 400

def test_csv_export_has_headers():
    r = client.get('/api/export/transactions.csv')
    assert r.status_code == 200
    assert 'date,time,type,amount,currency' in r.text


def test_invalid_transaction_time_is_rejected():
    a = client.post('/api/accounts', json={'name':'Main','currency':'LKR','opening_balance':'0'}).json()
    r = client.post('/api/transactions', json={'kind':'expense','amount':'10','currency':'LKR','occurred_on':date.today().isoformat(),'occurred_time':'25:61','account_id':a['id']})
    assert r.status_code == 422


def test_saved_tags_are_available_for_suggestions():
    a = client.post('/api/accounts', json={'name':'Main','currency':'LKR','opening_balance':'0'}).json()
    client.post('/api/transactions', json={'kind':'expense','amount':'10','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':a['id'],'tags':['work','essential']})
    names = {item['name'] for item in client.get('/api/tags').json()}
    assert {'work', 'essential'} <= names

def test_category_subcategory_color_and_full_path():
    parent = client.post('/api/categories', json={'name':'Food','kind':'expense','font_color':'#123456'}).json()
    child = client.post('/api/categories', json={'name':'Groceries','kind':'expense','parent_id':parent['id'],'font_color':'#654321'})
    assert child.status_code == 201, child.text
    assert child.json()['full_name'] == 'Food > Groceries'
    a = client.post('/api/accounts', json={'name':'Cash','currency':'LKR','opening_balance':'0'}).json()
    tx = client.post('/api/transactions', json={'kind':'expense','amount':'100','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':a['id'],'category_id':child.json()['id'],'tags':['food']})
    assert tx.status_code == 201, tx.text
    assert tx.json()['category_name'] == 'Food > Groceries'
    assert tx.json()['category_font_color'] == '#654321'

def test_category_and_tag_edit_delete_and_colors():
    category = client.post('/api/categories', json={'name':'Transport','kind':'expense','font_color':'#112233'}).json()
    updated = client.put(f"/api/categories/{category['id']}", json={'name':'Travel','kind':'expense','font_color':'#aabbcc'}).json()
    assert updated['name'] == 'Travel' and updated['font_color'] == '#aabbcc'
    tag = client.post('/api/tags', json={'name':'work','bg_color':'#ddeeff'}).json()
    updated_tag = client.put(f"/api/tags/{tag['id']}", json={'name':'office','bg_color':'#fedcba'}).json()
    assert updated_tag['name'] == 'office' and updated_tag['bg_color'] == '#fedcba'
    assert client.delete(f"/api/tags/{tag['id']}").status_code == 204
    assert client.delete(f"/api/categories/{category['id']}").status_code == 204

def test_transfers_appear_in_transaction_records_and_can_be_edited_deleted():
    a = client.post('/api/accounts', json={'name':'Source','currency':'LKR','opening_balance':'1000'}).json()
    b = client.post('/api/accounts', json={'name':'Destination','currency':'LKR','opening_balance':'0'}).json()
    created = client.post('/api/transfers', json={'source_account_id':a['id'],'destination_account_id':b['id'],'source_amount':'100','occurred_on':date.today().isoformat(),'occurred_time':'10:15','description':'Savings move','tags':['savings']})
    assert created.status_code == 201, created.text
    rows = client.get('/api/transactions').json()
    row = next(x for x in rows if x['kind'] == 'transfer')
    assert row['description'] == 'Savings move'
    assert row['destination_account_name'] == 'Destination'
    assert 'savings' in row['tags']
    edited = client.put(f"/api/transfers/{created.json()['id']}", json={'source_account_id':a['id'],'destination_account_id':b['id'],'source_amount':'150','occurred_on':date.today().isoformat(),'occurred_time':'10:20','description':'Updated move','tags':['savings','planned']})
    assert edited.status_code == 200, edited.text
    balances = {x['name']:x['balance'] for x in client.get('/api/accounts').json()}
    assert balances == {'Source':'850.00','Destination':'150.00'}
    assert client.delete(f"/api/transfers/{created.json()['id']}").status_code == 204
    balances = {x['name']:x['balance'] for x in client.get('/api/accounts').json()}
    assert balances == {'Source':'1000.00','Destination':'0.00'}

def test_balances_after_record_include_prior_transfers():
    a = client.post('/api/accounts', json={'name':'Timeline A','currency':'LKR','opening_balance':'1000'}).json()
    b = client.post('/api/accounts', json={'name':'Timeline B','currency':'LKR','opening_balance':'0'}).json()
    transfer = client.post('/api/transfers', json={'source_account_id':a['id'],'destination_account_id':b['id'],'source_amount':'200','occurred_on':'2026-01-01','occurred_time':'09:00'}).json()
    tx = client.post('/api/transactions', json={'kind':'expense','amount':'50','currency':'LKR','occurred_on':'2026-01-01','occurred_time':'10:00','account_id':a['id']}).json()
    after = {x['account_name']:x['balance'] for x in client.get(f"/api/records/expense/{tx['id']}/balances-after").json()}
    assert after['Timeline A'] == '750.00'
    assert after['Timeline B'] == '200.00'
    after_transfer = {x['account_name']:x['balance'] for x in client.get(f"/api/records/transfer/{transfer['id']}/balances-after").json()}
    assert after_transfer['Timeline A'] == '800.00'
    assert after_transfer['Timeline B'] == '200.00'


def test_category_delete_uncategorizes_without_deleting_transaction():
    account = client.post('/api/accounts', json={'name':'Category keep account','currency':'LKR','opening_balance':'0'}).json()
    parent = client.post('/api/categories', json={'name':'Parent to remove','kind':'expense'}).json()
    child = client.post('/api/categories', json={'name':'Child to keep','kind':'expense','parent_id':parent['id']}).json()
    created = client.post('/api/transactions', json={'kind':'expense','amount':'25','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':account['id'],'category_id':parent['id']})
    assert created.status_code == 201
    assert client.delete(f"/api/categories/{parent['id']}").status_code == 204
    records = client.get('/api/transactions').json()
    assert len(records) == 1
    assert records[0]['category_id'] is None
    categories = client.get('/api/categories').json()
    assert len(categories) == 1 and categories[0]['id'] == child['id'] and categories[0]['parent_id'] is None


def test_tag_delete_removes_tag_from_transactions_and_transfers_but_preserves_records():
    source = client.post('/api/accounts', json={'name':'Tag deletion source','currency':'LKR','opening_balance':'1000'}).json()
    destination = client.post('/api/accounts', json={'name':'Tag deletion destination','currency':'LKR','opening_balance':'0'}).json()
    expense = client.post('/api/transactions', json={'kind':'expense','amount':'20','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':source['id'],'tags':['remove-me','keep-me']})
    transfer = client.post('/api/transfers', json={'source_account_id':source['id'],'destination_account_id':destination['id'],'source_amount':'30','occurred_on':date.today().isoformat(),'tags':['remove-me','keep-me']})
    assert expense.status_code == 201 and transfer.status_code == 201
    tag = next(t for t in client.get('/api/tags').json() if t['name'] == 'remove-me')
    assert client.delete(f"/api/tags/{tag['id']}").status_code == 204
    records = client.get('/api/transactions').json()
    assert len(records) == 2
    assert all('remove-me' not in row['tags'] and 'keep-me' in row['tags'] for row in records)


def test_account_edit_and_delete_preserve_records():
    account = client.post('/api/accounts', json={'name':'Editable account','currency':'LKR','opening_balance':'100'}).json()
    updated = client.put(f"/api/accounts/{account['id']}", json={'name':'Renamed account','currency':'LKR','account_type':'savings','opening_balance':'150'})
    assert updated.status_code == 200, updated.text
    assert updated.json()['name'] == 'Renamed account'
    assert updated.json()['balance'] == '150.00'
    client.post('/api/transactions', json={'kind':'expense','amount':'10','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':account['id']})
    blocked = client.delete(f"/api/accounts/{account['id']}")
    assert blocked.status_code == 409
    assert len(client.get('/api/transactions').json()) == 1

def test_pending_payment_done_creates_expense_and_undo_removes_it():
    account = client.post('/api/accounts', json={'name':'Pending cash','currency':'LKR','opening_balance':'1000'}).json()
    category = client.post('/api/categories', json={'name':'Pending food','kind':'expense'}).json()
    pending = client.post('/api/pending-payments', json={'amount':'125.50','currency':'LKR','due_on':date.today().isoformat(),'due_time':'09:15','description':'Lunch bill','category_id':category['id'],'tags':['planned','food']})
    assert pending.status_code == 201, pending.text
    item = pending.json()
    assert item['tags'] == ['planned','food']
    mismatch = client.post(f"/api/pending-payments/{item['id']}/done", json={'account_id':account['id']})
    assert mismatch.status_code == 200, mismatch.text
    done = mismatch.json()
    assert done['transaction_record_id'].startswith('EXP-')
    assert len(client.get('/api/transactions').json()) == 1
    assert client.get('/api/accounts').json()[0]['balance'] == '874.50'
    undone = client.post(f"/api/pending-payments/{item['id']}/undo")
    assert undone.status_code == 200 and undone.json()['completed_transaction_id'] is None
    assert client.get('/api/transactions').json() == []
    assert client.get('/api/accounts').json()[0]['balance'] == '1000.00'

def test_pending_payment_rejects_wrong_currency_and_can_be_edited_deleted():
    lkr = client.post('/api/accounts', json={'name':'Pending LKR','currency':'LKR','opening_balance':'0'}).json()
    usd = client.post('/api/accounts', json={'name':'Pending USD','currency':'USD','opening_balance':'0'}).json()
    pending = client.post('/api/pending-payments', json={'amount':'10','currency':'LKR','due_on':date.today().isoformat(),'description':'Electricity'}).json()
    wrong = client.post(f"/api/pending-payments/{pending['id']}/done", json={'account_id':usd['id']})
    assert wrong.status_code == 400
    edited = client.put(f"/api/pending-payments/{pending['id']}", json={'amount':'20','currency':'LKR','due_on':date.today().isoformat(),'due_time':'11:30','description':'Electricity edited','tags':['monthly']})
    assert edited.status_code == 200 and edited.json()['amount'] == '20.00'
    assert edited.json()['description'] == 'Electricity edited'
    assert client.delete(f"/api/pending-payments/{pending['id']}").status_code == 204
    assert client.get('/api/pending-payments').json() == []

def test_pending_completion_uses_colombo_local_date_and_time(monkeypatch):
    account = client.post('/api/accounts', json={'name':'Colombo time account','currency':'LKR','opening_balance':'0'}).json()
    pending = client.post('/api/pending-payments', json={
        'kind':'income','amount':'100','due_on':'2026-12-02','description':'Timezone test'
    }).json()
    fixed_utc = datetime(2026, 12, 2, 18, 45, tzinfo=__import__('datetime').timezone.utc)
    monkeypatch.setattr(finance, 'app_now', lambda: fixed_utc.astimezone(finance.APP_TIME_ZONE))
    completed = client.post(f"/api/pending-payments/{pending['id']}/done", json={'account_id':account['id']})
    assert completed.status_code == 200, completed.text
    tx = client.get('/api/transactions').json()[0]
    assert tx['occurred_on'] == '2026-12-03'
    assert tx['occurred_time'] == '00:15'


def test_manually_entered_transaction_and_transfer_datetime_are_preserved():
    account = client.post('/api/accounts', json={'name':'Manual datetime account','currency':'LKR','opening_balance':'1000'}).json()
    other = client.post('/api/accounts', json={'name':'Manual datetime savings','currency':'LKR','opening_balance':'0'}).json()
    tx = client.post('/api/transactions', json={
        'kind':'expense','amount':'10','currency':'LKR','occurred_on':'2026-02-14',
        'occurred_time':'23:47','description':'Manual transaction','account_id':account['id']
    })
    assert tx.status_code == 201, tx.text
    transfer = client.post('/api/transfers', json={
        'source_account_id':account['id'],'destination_account_id':other['id'],
        'source_amount':'20','destination_amount':'20','occurred_on':'2026-02-15',
        'occurred_time':'00:12','description':'Manual transfer'
    })
    assert transfer.status_code == 201, transfer.text
    saved_tx = next(row for row in client.get('/api/transactions').json() if row['id'] == tx.json()['id'])
    saved_transfer = client.get('/api/transfers').json()[0]
    assert (saved_tx['occurred_on'], saved_tx['occurred_time']) == ('2026-02-14', '23:47')
    assert (saved_transfer['occurred_on'], saved_transfer['occurred_time']) == ('2026-02-15', '00:12')


def test_pending_income_without_currency_uses_selected_account_currency():
    account = client.post('/api/accounts', json={'name':'Expected income USD','currency':'USD','opening_balance':'0'}).json()
    category = client.post('/api/categories', json={'name':'Consulting income','kind':'income'}).json()
    pending = client.post('/api/pending-payments', json={
        'kind':'income','amount':'125.50','due_on':date.today().isoformat(),
        'due_time':'10:15','description':'Consulting invoice','category_id':category['id'],'tags':['client']
    })
    assert pending.status_code == 201, pending.text
    item = pending.json()
    assert item['kind'] == 'income' and item['currency'] is None and item['amount'] == '125.50'
    completed = client.post(f"/api/pending-payments/{item['id']}/done", json={'account_id':account['id']})
    assert completed.status_code == 200, completed.text
    assert completed.json()['transaction_record_id'].startswith('INC-')
    tx = client.get('/api/transactions').json()[0]
    assert tx['kind'] == 'income' and tx['currency'] == 'USD' and tx['amount'] == '125.50'
    assert client.get('/api/accounts').json()[0]['balance'] == '125.50'


def test_deleting_completed_pending_row_keeps_transaction_and_allows_duplication():
    account = client.post('/api/accounts', json={'name':'Pending lifecycle account','currency':'LKR','opening_balance':'0'}).json()
    pending = client.post('/api/pending-payments', json={
        'kind':'expense','amount':'42','due_on':date.today().isoformat(),'description':'Completed bill'
    }).json()
    completed = client.post(f"/api/pending-payments/{pending['id']}/done", json={'account_id':account['id']})
    assert completed.status_code == 200
    transaction_id = completed.json()['completed_transaction_id']
    tx = next(t for t in client.get('/api/transactions').json() if t['id'] == transaction_id)
    assert tx['is_pending_origin'] is True

    assert client.delete(f"/api/pending-payments/{pending['id']}").status_code == 204
    transactions = client.get('/api/transactions').json()
    assert len(transactions) == 1
    assert transactions[0]['id'] == transaction_id
    assert transactions[0]['is_pending_origin'] is False


def test_deleting_transaction_created_from_pending_also_deletes_pending_row():
    account = client.post('/api/accounts', json={'name':'Pending cascade account','currency':'LKR','opening_balance':'0'}).json()
    pending = client.post('/api/pending-payments', json={
        'kind':'income','amount':'90','due_on':date.today().isoformat(),'description':'Pending salary'
    }).json()
    completed = client.post(f"/api/pending-payments/{pending['id']}/done", json={'account_id':account['id']})
    transaction_id = completed.json()['completed_transaction_id']

    assert client.delete(f"/api/transactions/{transaction_id}").status_code == 204
    assert client.get('/api/transactions').json() == []
    assert client.get('/api/pending-payments').json() == []


def test_completed_pending_record_cannot_be_edited():
    account = client.post('/api/accounts', json={'name':'Pending edit account','currency':'LKR','opening_balance':'0'}).json()
    pending = client.post('/api/pending-payments', json={
        'kind':'expense','amount':'15','due_on':date.today().isoformat(),'description':'No edit while done'
    }).json()
    client.post(f"/api/pending-payments/{pending['id']}/done", json={'account_id':account['id']})
    response = client.put(f"/api/pending-payments/{pending['id']}", json={
        'kind':'expense','amount':'20','due_on':date.today().isoformat(),'description':'Changed'
    })
    assert response.status_code == 400
    assert 'Undo' in response.json()['detail']


def test_pending_record_saves_account_currency_and_uses_completion_timestamp():
    account = client.post('/api/accounts', json={'name':'Pending account','currency':'USD','opening_balance':'0'}).json()
    old_due = (date.today() - timedelta(days=30)).isoformat()
    pending = client.post('/api/pending-payments', json={
        'kind':'expense','amount':'12.50','currency':'USD','account_id':account['id'],
        'due_on':old_due,'due_time':'01:05','description':'Old due date bill'
    })
    assert pending.status_code == 201, pending.text
    item = pending.json()
    assert item['account_id'] == account['id']
    assert item['account_name'] == 'Pending account'
    assert item['currency'] == 'USD'

    completed = client.post(f"/api/pending-payments/{item['id']}/done", json={})
    assert completed.status_code == 200, completed.text
    tx = client.get('/api/transactions').json()[0]
    assert tx['occurred_on'] == date.today().isoformat()
    assert tx['occurred_time'] != '01:05'
    assert tx['currency'] == 'USD'


def test_pending_transaction_rejects_investment_account():
    investment = client.post('/api/accounts', json={'name':'Investment','currency':'LKR','account_type':'investment','opening_balance':'0'}).json()
    response = client.post('/api/pending-payments', json={
        'amount':'100','currency':'LKR','account_id':investment['id'],
        'due_on':date.today().isoformat(),'description':'Should reject investment account'
    })
    assert response.status_code == 400
    assert 'Investment accounts' in response.json()['detail']


def test_transaction_tag_insertion_order_is_preserved():
    account = client.post('/api/accounts', json={'name': 'Main', 'currency': 'LKR', 'opening_balance': '0'}).json()
    created = client.post('/api/transactions', json={
        'kind': 'expense', 'amount': '10', 'currency': 'LKR',
        'occurred_on': date.today().isoformat(), 'account_id': account['id'],
        'tags': ['zebra', 'alpha', 'middle'],
    })
    assert created.status_code == 201, created.text
    assert created.json()['tags'] == ['zebra', 'alpha', 'middle']
    fetched = client.get('/api/transactions').json()[0]
    assert fetched['tags'] == ['zebra', 'alpha', 'middle']


def test_category_and_tag_counts_include_pending_records_and_tag_changes_propagate():
    account = client.post('/api/accounts', json={'name': 'Main', 'currency': 'LKR', 'opening_balance': '0'}).json()
    category = client.post('/api/categories', json={'name': 'Bills', 'kind': 'expense'}).json()
    pending = client.post('/api/pending-payments', json={
        'amount': '25', 'currency': 'LKR', 'account_id': account['id'],
        'due_on': date.today().isoformat(), 'description': 'Internet bill',
        'category_id': category['id'], 'tags': ['new-tag', 'utilities'],
    })
    assert pending.status_code == 201, pending.text
    category_rows = {item['id']: item for item in client.get('/api/categories').json()}
    assert category_rows[category['id']]['record_count'] == 1
    tag_rows = {item['name']: item for item in client.get('/api/tags').json()}
    assert tag_rows['new-tag']['record_count'] == 1
    tag_id = tag_rows['new-tag']['id']
    renamed = client.put(f'/api/tags/{tag_id}', json={'name': 'renamed-tag', 'bg_color': '#e8eefc'})
    assert renamed.status_code == 200, renamed.text
    pending_after_rename = client.get('/api/pending-payments').json()[0]
    assert pending_after_rename['tags'] == ['renamed-tag', 'utilities']
    assert {item['name'] for item in client.get('/api/tags').json()} >= {'renamed-tag', 'utilities'}
    assert client.delete(f'/api/tags/{tag_id}').status_code == 204
    pending_after_delete = client.get('/api/pending-payments').json()[0]
    assert pending_after_delete['tags'] == ['utilities']
    category_deleted = client.delete(f"/api/categories/{category['id']}")
    assert category_deleted.status_code == 204
    assert client.get('/api/pending-payments').json()[0]['category_id'] is None


def test_health_endpoint_checks_database_connection():
    response = client.get('/api/health')
    assert response.status_code == 200
    assert response.json()['status'] == 'ok'
    assert response.json()['database'] == 'ready'


def test_chart_summary_uses_full_category_and_subcategory_path():
    account = client.post('/api/accounts', json={'name':'Chart label account','currency':'LKR','opening_balance':'0'}).json()
    parent = client.post('/api/categories', json={'name':'Transport','kind':'expense'}).json()
    child = client.post('/api/categories', json={'name':'Fuel','kind':'expense','parent_id':parent['id']}).json()
    created = client.post('/api/transactions', json={'kind':'expense','amount':'125','currency':'LKR','occurred_on':date.today().isoformat(),'account_id':account['id'],'category_id':child['id']})
    assert created.status_code == 201, created.text
    summary = client.get('/api/reports/summary').json()
    assert summary['expenses_by_category'] == [{'category':'Transport > Fuel','currency':'LKR','amount':'125.00'}]

def test_payment_type_default_account_and_transaction_location():
    account = client.post('/api/accounts', json={'name':'Wallet','currency':'LKR','opening_balance':'0','sort_order':2}).json()
    payment_type = client.post('/api/payment-types', json={'name':'Cash','default_account_id':account['id']})
    assert payment_type.status_code == 201, payment_type.text
    tx = client.post('/api/transactions', json={
        'kind':'expense','amount':'125','currency':'LKR','occurred_on':date.today().isoformat(),
        'account_id':account['id'],'payment_type_id':payment_type.json()['id'],
        'location':'Galle Fort','description':'Lunch'
    })
    assert tx.status_code == 201, tx.text
    assert tx.json()['location'] == 'Galle Fort'
    assert tx.json()['payment_type_id'] == payment_type.json()['id']
    assert client.get('/api/payment-types').json()[0]['default_account_id'] == account['id']


def test_account_dropdown_order_is_persisted():
    second = client.post('/api/accounts', json={'name':'Wallet','currency':'LKR','opening_balance':'0','sort_order':0}).json()
    first = client.post('/api/accounts', json={'name':'Bank','currency':'LKR','opening_balance':'0','sort_order':1}).json()
    assert [a['name'] for a in client.get('/api/accounts').json()] == ['Wallet','Bank']
    client.put(f"/api/accounts/{first['id']}", json={'name':'Bank','currency':'LKR','account_type':'bank','opening_balance':'0','sort_order':0})
    client.put(f"/api/accounts/{second['id']}", json={'name':'Wallet','currency':'LKR','account_type':'bank','opening_balance':'0','sort_order':1})
    assert [a['name'] for a in client.get('/api/accounts').json()] == ['Bank','Wallet']
