ALTER TABLE outbox ADD COLUMN traceparent text DEFAULT current_setting('repomind.traceparent',true);
