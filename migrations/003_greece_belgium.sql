-- Greece and Belgium join the live leagues (29 Nov 2026): they passed the Tier 1 walk-forward gate
-- (review/TIER1.md). Data only: two rows in the leagues seed table, no schema change.
INSERT OR IGNORE INTO leagues (code, name, country) VALUES
    ('GREEK', 'Super League Greece', 'Greece'),
    ('BELG',  'Belgian Pro League',  'Belgium');
