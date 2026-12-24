-- Sample data + practice queries (run after schema.sql, Supabase SQL Editor)
INSERT INTO users (email, password_hash, full_name)
VALUES ('demo@example.com','demo-hash-not-real','Demo User')
ON CONFLICT (email) DO NOTHING;
INSERT INTO companies (name, location) VALUES ('Cloud Gen','Dhaka')
ON CONFLICT (name, location) DO NOTHING;
INSERT INTO jobs (user_id, company_id, title, location, salary_min, salary_max)
SELECT u.id, c.id, 'JavaScript Developer','Dhaka',30000,50000
FROM users u, companies c WHERE u.email='demo@example.com' AND c.name='Cloud Gen';
INSERT INTO applications (job_id, status, applied_at)
SELECT id,'applied',CURRENT_DATE FROM jobs ORDER BY id DESC LIMIT 1
ON CONFLICT (job_id) DO NOTHING;

-- JOIN: applications with job + company + user
SELECT u.email, c.name AS company, j.title, a.status, a.applied_at
FROM applications a
JOIN jobs j ON j.id=a.job_id
LEFT JOIN companies c ON c.id=j.company_id
JOIN users u ON u.id=j.user_id
ORDER BY a.applied_at DESC;

-- Count by status
SELECT status, COUNT(*) AS total FROM applications GROUP BY status ORDER BY total DESC;
-- Update / delete examples
-- UPDATE applications SET status='interview', updated_at=NOW() WHERE id=1;
-- DELETE FROM notes WHERE id=1;
