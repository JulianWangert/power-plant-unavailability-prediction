-- Repository-owned analytics and model namespaces.
-- Keep this script transaction-neutral so rebuild runners own the transaction.

CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS ml;
