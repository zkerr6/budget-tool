-- Keep existing category IDs and any user-supplied category with the same name.
INSERT OR IGNORE INTO categories (name, color) VALUES
    ('Travel', '#0284C7'),
    ('Giving', '#C026D3'),
    ('Services', '#64748B'),
    ('Fees and interest', '#B45309');
