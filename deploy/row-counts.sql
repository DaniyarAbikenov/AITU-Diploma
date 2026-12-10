-- number of rows of every table: counts only, no data
select format('select %L, count(*) from %I', tablename, tablename)
from pg_tables where schemaname = 'public' order by tablename
\gexec
