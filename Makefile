.PHONY: seed test demo build

seed:
	cd backend && .venv/bin/python seed.py

test:
	cd backend && .venv/bin/python -m pytest -v

build:
	cd frontend && npm run build

demo: seed
	@echo "Starting MediFlow AI Backend (:8000) & Frontend (:5173)..."
	@bash -c 'trap "kill 0" EXIT; \
		(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) & \
		(cd frontend && npm run dev) & \
		wait'
