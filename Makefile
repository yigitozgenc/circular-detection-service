.PHONY: help install dev-install run start start-all stop down triton-start triton-stop postgres-start postgres-stop loki-start loki-stop grafana-start grafana-stop monitoring-start monitoring-stop minio-start minio-stop prometheus-start prometheus-stop metrics-start metrics-stop test test-stage1 test-stage2 clean docker-build docker-run sync lock

help:
	@echo "Available commands:"
	@echo "  make install        - Install dependencies with uv"
	@echo "  make dev-install    - Install with dev dependencies"
	@echo "  make sync           - Sync dependencies with uv"
	@echo "  make lock           - Update uv.lock"
	@echo "  make start          - Start all services (Triton + API)"
	@echo "  make start-all      - Start Triton and API services"
	@echo "  make stop           - Stop all services"
	@echo "  make down           - Stop and remove all containers"
	@echo "  make triton-start   - Start Triton server only"
	@echo "  make triton-stop    - Stop Triton server"
	@echo "  make postgres-start - Start PostgreSQL server"
	@echo "  make postgres-stop  - Stop PostgreSQL server"
	@echo "  make loki-start     - Start Loki (log aggregation)"
	@echo "  make loki-stop      - Stop Loki"
	@echo "  make grafana-start  - Start Grafana (visualization)"
	@echo "  make grafana-stop   - Stop Grafana"
	@echo "  make monitoring-start - Start all monitoring services (Loki, Promtail, Grafana)"
	@echo "  make monitoring-stop  - Stop all monitoring services"
	@echo "  make minio-start      - Start MinIO (object storage)"
	@echo "  make minio-stop       - Stop MinIO"
	@echo "  make prometheus-start - Start Prometheus (metrics collection)"
	@echo "  make prometheus-stop  - Stop Prometheus"
	@echo "  make metrics-start    - Start all metrics services (Prometheus)"
	@echo "  make metrics-stop     - Stop all metrics services"
	@echo "  make run            - Run the API service only (starts dependencies automatically)"
	@echo "  make test           - Run all tests"
	@echo "  make test-stage1    - Run Stage 1 tests"
	@echo "  make test-stage2    - Run Stage 2 tests"
	@echo "  make clean          - Clean temporary files"
	@echo "  make docker-build   - Build Docker image"
	@echo "  make docker-run     - Run Docker container"
	@echo "  make format         - Format code with black"
	@echo "  make lint           - Lint code with ruff"

install:
	uv sync

dev-install:
	uv sync --extra dev

sync:
	uv sync

lock:
	uv lock

# Start all services (Triton + API)
start: triton-start
	@echo "Waiting for Triton to be ready..."
	@sleep 5
	@$(MAKE) run

start-all: start

# Start Triton server
triton-start:
	@echo "Starting Triton Inference Server..."
	docker-compose up -d triton
	@echo "Triton starting... (waiting for health check)"
	@timeout 60 bash -c 'until curl -s http://localhost:8001/v2/health/ready > /dev/null; do sleep 2; done' || echo "Triton health check timeout - check logs: docker-compose logs triton"

# Stop Triton server
triton-stop:
	@echo "Stopping Triton Inference Server..."
	docker-compose stop triton

# Start PostgreSQL server
postgres-start:
	@echo "Starting PostgreSQL server..."
	@docker-compose up -d postgres
	@echo "Waiting for PostgreSQL to be ready..."
	@timeout 30 bash -c 'until docker-compose exec -T postgres pg_isready -U $${POSTGRES_USER:-circular_detector} -d $${POSTGRES_DB:-circular_detector_db} > /dev/null 2>&1; do sleep 1; done' || echo "PostgreSQL health check timeout - check logs: docker-compose logs postgres"

# Stop PostgreSQL server
postgres-stop:
	@echo "Stopping PostgreSQL server..."
	docker-compose stop postgres

# Start Loki and Promtail
loki-start:
	@echo "Starting Loki (log aggregation)..."
	@docker-compose stop loki promtail 2>/dev/null || true
	@docker-compose up -d loki promtail
	@echo "Waiting for Loki to be ready..."
	@timeout 30 bash -c 'until curl -s http://localhost:3100/ready > /dev/null; do sleep 1; done' || echo "Loki health check timeout - check logs: docker-compose logs loki"
	@echo "Loki is ready at http://localhost:3100"

# Stop Loki and Promtail
loki-stop:
	@echo "Stopping Loki and Promtail..."
	docker-compose stop loki promtail

# Start Grafana
grafana-start:
	@echo "Starting Grafana (visualization)..."
	@docker-compose up -d grafana
	@echo "Waiting for Grafana to be ready..."
	@timeout 30 bash -c 'until curl -s http://localhost:3000/api/health > /dev/null; do sleep 1; done' || echo "Grafana health check timeout - check logs: docker-compose logs grafana"
	@echo "Grafana is ready at http://localhost:3000"
	@echo "Default credentials: admin / admin"

# Stop Grafana
grafana-stop:
	@echo "Stopping Grafana..."
	docker-compose stop grafana

# Start all monitoring services
monitoring-start: loki-start grafana-start
	@echo "All monitoring services started!"
	@echo "  - Loki: http://localhost:3100"
	@echo "  - Grafana: http://localhost:3000 (admin/admin)"

# Stop all monitoring services
monitoring-stop: loki-stop grafana-stop
	@echo "All monitoring services stopped"

# Start MinIO
minio-start:
	@echo "Starting MinIO (object storage)..."
	@docker-compose up -d minio
	@echo "Waiting for MinIO to be ready..."
	@timeout 30 bash -c 'until curl -s http://localhost:9000/minio/health/live > /dev/null; do sleep 1; done' || echo "MinIO health check timeout - check logs: docker-compose logs minio"
	@echo "MinIO is ready!"
	@echo "  - API: http://localhost:9000"
	@echo "  - Console: http://localhost:9001"
	@echo "Default credentials: minioadmin / minioadmin"

# Stop MinIO
minio-stop:
	@echo "Stopping MinIO..."
	@docker-compose stop minio

# Start Prometheus
prometheus-start:
	@echo "Starting Prometheus (metrics collection)..."
	@docker-compose stop prometheus 2>/dev/null || true
	@docker-compose up -d prometheus
	@echo "Waiting for Prometheus to be ready..."
	@timeout 30 bash -c 'until curl -s http://localhost:9090/-/healthy > /dev/null; do sleep 1; done' || echo "Prometheus health check timeout - check logs: docker-compose logs prometheus"
	@echo "Prometheus is ready at http://localhost:9090"

# Stop Prometheus
prometheus-stop:
	@echo "Stopping Prometheus..."
	@docker-compose stop prometheus

# Start all metrics services
metrics-start: prometheus-start
	@echo "All metrics services started!"
	@echo "  - Prometheus: http://localhost:9090"

# Stop all metrics services
metrics-stop: prometheus-stop
	@echo "All metrics services stopped"

# Stop all services
stop:
	@echo "Stopping all services..."
	docker-compose stop
	@echo "Stopping API service (if running)..."
	@pkill -f "uvicorn src.circular_detector.service:app" || true
	@echo "Note: Monitoring services (Loki, Grafana) are still running"
	@echo "To stop them: make monitoring-stop"

# Stop and remove all containers
down:
	@echo "Stopping and removing all containers..."
	docker-compose down
	@echo "Stopping API service (if running)..."
	@pkill -f "uvicorn src.circular_detector.service:app" || true
	@echo "All containers removed"

# Run API service only (assumes Triton and PostgreSQL are running)
run:
	@echo "Starting dependencies..."
	@echo "Starting PostgreSQL..."
	@docker-compose up -d postgres || true
	@echo "Waiting for PostgreSQL to be ready..."
	@timeout 30 bash -c 'until docker-compose exec -T postgres pg_isready -U $${POSTGRES_USER:-circular_detector} -d $${POSTGRES_DB:-circular_detector_db} > /dev/null 2>&1; do sleep 1; done' || echo "PostgreSQL check timeout"
	@echo "Starting Triton..."
	@make triton-start
	@echo "Starting MinIO (object storage)..."
	@docker-compose stop minio 2>/dev/null || true
	@docker-compose up -d minio || true
	@echo "Waiting for MinIO to be ready..."
	@timeout 30 bash -c 'until curl -s http://localhost:9000/minio/health/live > /dev/null; do sleep 1; done' || echo "MinIO check timeout"
	@echo "Starting Prometheus (metrics)..."
	@docker-compose stop prometheus 2>/dev/null || true
	@docker-compose up -d prometheus || true
	@echo "Starting Loki (log aggregation)..."
	@docker-compose stop loki promtail 2>/dev/null || true
	@docker-compose up -d loki promtail || true
	@echo "Starting Grafana (visualization)..."
	@docker-compose stop grafana 2>/dev/null || true
	@docker-compose up -d grafana || true
	@echo "Waiting for Triton to be ready..."
	@sleep 5
	@echo "Starting API service..."
	@echo "MinIO Console: http://localhost:9001 (minioadmin/minioadmin)"
	@echo "Prometheus: http://localhost:9090"
	@echo "Logs are being collected by Loki. View at http://localhost:3000 (Grafana should be ready)"
	uv run uvicorn src.circular_detector.service:app --reload --host 0.0.0.0 --port 8000

test:
	@echo "Running all tests..."
	@./test_stage1.sh
	@./test_stage2.sh

test-stage1:
	@./test_stage1.sh

test-stage2:
	@./test_stage2.sh

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf build/ dist/ .pytest_cache/ .ruff_cache/
	rm -rf .venv/

docker-build:
	docker build -t circular-detector:latest .

docker-run:
	docker run -p 8000:8000 \
		-v $(PWD)/models:/app/models \
		-v circular_detector_storage:/tmp/circular_detector_storage \
		circular-detector:latest

format:
	uv run black src/ tests/

lint:
	uv run ruff check src/ tests/