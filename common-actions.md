cd /Users/costasskoutelis/srv/docker/obsidian-ai

# Start (or restart) everything in the background
docker compose up -d
docker compose restart rag        # just the RAG API (re-index, reload code)

# Stop without removing (containers remain)
docker compose stop

# Stop AND remove containers (volumes kept unless you add -v)
docker compose down

# After you edit rag/app.py, rebuild only that service and run:
docker compose build rag
docker compose up -d rag