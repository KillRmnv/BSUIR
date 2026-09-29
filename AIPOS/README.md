# Hardware and Software of Networks

## Contents

- `5 лаба/server.py` - caching HTTP proxy written in Python. Run it as
  `python server.py <server_ip>`; it listens on port 8888 and caches GET responses for
  60 seconds (`CACHE_TTL`): a fresh cached copy is served directly, an expired one is
  re-fetched from the origin server (port 80) and written to the cache file.
- `материалы/` - lab manuals (Лабораторная работа 1-5) and lectures
  (Лекция 1-14, computer networks course).
