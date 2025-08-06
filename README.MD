sudo pacman -S postgresql
sudo -iu postgres initdb --locale=C.UTF-8 --encoding=UTF8 -D /var/lib/postgres/data

sudo -iu postgres
psql
CREATE ROLE _user WITH LOGIN PASSWORD 'pass';
CREATE DATABASE sajatadatbazis OWNER _user;
GRANT ALL PRIVILEGES ON DATABASE sajatadatbazis TO _user;
\q
exit
