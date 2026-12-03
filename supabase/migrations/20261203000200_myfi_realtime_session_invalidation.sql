-- Private Realtime Broadcast authorization for MyFi session invalidation.
-- Each authenticated user may subscribe only to their own security topic.
DROP POLICY IF EXISTS "myfi_users_receive_own_security_events" ON realtime.messages;

CREATE POLICY "myfi_users_receive_own_security_events"
ON realtime.messages
FOR SELECT
TO authenticated
USING (
    realtime.topic() = 'myfi-security:' || (SELECT auth.uid())::text
);
