CREATE TABLE Login_Attempts (
	username VARCHAR(255) PRIMARY KEY NOT NULL,	-- no FK to User: unknown usernames are tracked too (no user enumeration)
	failed_attempts INTEGER NOT NULL DEFAULT 0,	-- failed logins since last success / last lockout
	locked_until REAL				-- Epoch seconds, NULL = not locked
);
