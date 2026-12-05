"""Shared constructors for Gateway schema migration test cases."""


def _legacy_v1(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TABLE gateway_runs_v1 (
                id VARCHAR(40) PRIMARY KEY, owner VARCHAR(128) NOT NULL,
                idempotency_key VARCHAR(128) NOT NULL, request_hash VARCHAR(64) NOT NULL,
                fingerprint VARCHAR(64) NOT NULL, plan JSON NOT NULL,
                state VARCHAR(32) NOT NULL, created_at INTEGER NOT NULL,
                started_at INTEGER NOT NULL, approved_until INTEGER NOT NULL,
                approval_id VARCHAR(64) NOT NULL, handle JSON, result JSON,
                error TEXT NOT NULL, lease_until INTEGER NOT NULL,
                lease_token VARCHAR(64) NOT NULL, cancel_requested BOOLEAN NOT NULL,
                slot_reserved BOOLEAN NOT NULL,
                CONSTRAINT gateway_owner_request_v1 UNIQUE(owner, idempotency_key)
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO gateway_runs_v1 VALUES (
                '0123456789abcdef0123456789abcdef', 'owner-a', 'stable-key',
                'request-hash', 'plan-fingerprint', '{"schema_version":1}',
                'succeeded', 100, 110, 0, '', '{"id":"provider-id"}',
                '{"simulation":true}', '', 0, '', FALSE, FALSE
            )
        """)
        connection.exec_driver_sql("""
            CREATE TABLE gateway_oauth_tokens_v1 (
                token_hash VARCHAR(64) PRIMARY KEY, kind VARCHAR(16) NOT NULL,
                client_id VARCHAR(128) NOT NULL, subject VARCHAR(64) NOT NULL,
                scope TEXT NOT NULL, resource TEXT NOT NULL, expires_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL, revoked BOOLEAN NOT NULL
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO gateway_oauth_tokens_v1 VALUES
            ('secret-hash', 'refresh', 'client', 'owner', 'scope', 'resource', 200, 50, FALSE)
        """)
        connection.exec_driver_sql("""
            CREATE TABLE gateway_control_v1 (
                id INTEGER PRIMARY KEY, active_count INTEGER NOT NULL,
                worker_seen_at INTEGER NOT NULL
            )
        """)
        connection.exec_driver_sql("INSERT INTO gateway_control_v1 VALUES (1, 0, 123)")
