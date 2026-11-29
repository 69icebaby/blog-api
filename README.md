# Blog API — Homework 4

## Seed data

Install dependencies and create the schema, then seed the database:

```powershell
python manage.py migrate
python manage.py seed
```

The seed command creates sample users, categories, tags, posts and comments. Use `--users`, `--posts` and `--comments` to choose counts, or `--clear` to replace generated content while keeping superusers:

```powershell
python manage.py seed --users 50 --posts 300 --comments 1500
python manage.py seed --clear
```

## ORM query examples

Run the read-only query examples with:

```powershell
python manage.py queries
```

Run one query by number, including a data-changing query, with `--number`. Add `--sql` to display the SQL Django executed:

```powershell
python manage.py queries --number 31
python manage.py queries --number 6 --sql
```

Example output:

```text
#6 has_drafts — 1 SQL query
  True
```

Queries 40–44 change data, so the default command skips them. Run those individually with `--number`; reseed with `python manage.py seed --clear` to restore sample data.


## Admin

The admin panel uses Django Unfold. Create a superuser and start the development server with:

```powershell
python manage.py createsuperuser
python manage.py runserver
```

Posts include status tabs, filters, row actions, inline comments and a rich text body editor. The dashboard shows totals, posts by category, top authors and the published/draft share.

Screenshots for submission belong in `docs/screenshots/`: `dashboard.png`, `post-list.png`, `post-edit.png` and `user-list.png`.

## API

| Method | URL | Access | Purpose |
|---|---|---|---|
| POST | `/api/auths/v1/users/register` | Public | Register with email, first name, last name and password |
| POST | `/api/auths/v1/users/login` | Public | Log in; read `X-Access-Token` and `X-Refresh-Token` from response headers |
| POST | `/api/auths/v1/token/refresh` | Public | Send `{"refresh": "..."}`; read the new `X-Access-Token` header |
| GET, PATCH | `/api/auths/v1/users/me` | Login required | Read or update your first and last name |
| GET | `/api/blog/v1/categories` | Public | List categories alphabetically |
| GET | `/api/blog/v1/tags` | Public | List tags alphabetically |
| GET | `/api/blog/v1/posts?page=1&category=django` | Public | List published posts, 10 per page; category is optional |
| POST | `/api/blog/v1/posts` | Login required | Create a post; author and slug are assigned by the API |
| GET | `/api/blog/v1/posts/<id>` | Public | Read a published post or your own draft |
| PATCH | `/api/blog/v1/posts/<id>` | Post author | Update a post |
| DELETE | `/api/blog/v1/posts/<id>` | Author or staff | Delete a post |
| GET | `/api/blog/v1/posts/<id>/comments` | Public | List comments on a published post |
| POST | `/api/blog/v1/posts/<id>/comments` | Login required | Comment on a published post |

Login example body:

```json
{"email": "student@example.com", "password": "your-password"}
```

Use the returned access token in `Authorization: Bearer <access token>`. Access tokens expire after 15 minutes; refresh tokens expire after one day.

Post creation example:

```json
{"title": "My first API post", "body": "Text of the post.", "category": 2, "tags": [1, 5], "status": "draft"}
```

The Postman collection with requests for every endpoint is in `docs/blog-api.postman_collection.json`.

## Redis and Celery

Redis is used for category and tag caches and as the Celery broker. Set `BLOG_REDIS_URL=redis://localhost:6379/0` in `settings/.env`.

Start Redis in Docker:

```powershell
docker run -d --name blog-redis -p 6379:6379 redis:7
```

Or, if the container already exists:

```powershell
docker start blog-redis
docker exec -it blog-redis redis-cli ping
```

The ping should return `PONG`. Then prepare and run the project in the first terminal:

```powershell
python -m pip install -r requirements/dev.txt
python manage.py migrate
python manage.py seed
python manage.py runserver
```

Start the worker in a second terminal (Windows):

```powershell
celery -A settings worker --loglevel=info --pool=solo
```

The local email backend prints new comment notifications in the worker terminal. It does not send real email.
