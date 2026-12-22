-- MedGraph account setup: cost guardrail, warehouse, database, schema.
-- Idempotent: safe to re-run. Uses IF NOT EXISTS and never CREATE OR REPLACE.
-- Statements are separated by semicolons, and comments contain none, so a
-- simple split-on-semicolon runner is safe.

USE ROLE ACCOUNTADMIN;

-- Cost guardrail: 10 credits per month, notify at 75 percent, suspend at 100 percent.
CREATE RESOURCE MONITOR IF NOT EXISTS MEDGRAPH_MONITOR
  WITH CREDIT_QUOTA = 10
       FREQUENCY = MONTHLY
       START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
    ON 75 PERCENT DO NOTIFY
    ON 100 PERCENT DO SUSPEND;

-- WAREHOUSE_TYPE is explicit: without it the account default applies, which
-- can be ADAPTIVE and then ignores size, auto-suspend and initial suspension.
CREATE WAREHOUSE IF NOT EXISTS MEDGRAPH_WH
  WITH WAREHOUSE_TYPE = STANDARD
       WAREHOUSE_SIZE = 'XSMALL'
       AUTO_SUSPEND = 60
       AUTO_RESUME = TRUE
       INITIALLY_SUSPENDED = TRUE
       RESOURCE_MONITOR = MEDGRAPH_MONITOR;

-- Re-attach the monitor even if the warehouse already existed, so the
-- guardrail is never skipped by IF NOT EXISTS.
ALTER WAREHOUSE MEDGRAPH_WH SET RESOURCE_MONITOR = MEDGRAPH_MONITOR;

CREATE DATABASE IF NOT EXISTS MEDGRAPH_DB;

CREATE SCHEMA IF NOT EXISTS MEDGRAPH_DB.CORE;
