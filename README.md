# Circular Object Detection Service

A production-grade microservice for detecting circular objects in images using YOLOv8-Segmentation models deployed on NVIDIA Triton Inference Server. This service provides a complete ML pipeline including model training, deployment, and serving with comprehensive monitoring and observability.

## 🏗️ Architecture

The service follows a microservices architecture with the following components:

```
┌─────────────────┐
│   FastAPI API   │ ← REST API endpoints
│   (Port 8000)   │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
┌───▼───┐ ┌──▼────────┐
│Triton │ │ PostgreSQL│
│:8001  │ │   :5432   │
└───────┘ └───────────┘
    │
┌───▼──────────┐
│  MinIO/S3    │
│   :9000      │
└──────────────┘

Monitoring Stack:
├── Prometheus :9090 (Metrics)
├── Loki :3100 (Logs)
├── Grafana :3000 (Visualization)
└── Promtail (Log shipper)
```

## 📦 Services Overview

### Core Services

#### 1. **FastAPI Application** (`circular-detector-api`)
- **Port**: 8000
- **Purpose**: Main REST API service
- **Features**:
  - Image upload and management
  - Object detection via Triton
  - Visualization generation
  - Health checks and metrics
- **Tech Stack**: FastAPI, Uvicorn, Pydantic

#### 2. **NVIDIA Triton Inference Server** (`triton-inference-server`)
- **Ports**: 
  - 8001 (HTTP)
  - 8002 (gRPC)
  - 8003 (Metrics)
- **Purpose**: High-performance model serving
- **Models**: YOLOv8-Segmentation (ONNX format)
- **Features**: 
  - GPU acceleration support
  - Dynamic batching
  - Model versioning

#### 3. **PostgreSQL Database** (`circular-detector-postgres`)
- **Port**: 5432
- **Purpose**: Metadata storage
- **Schema**: 
  - Image records
  - Detection results
  - Circular object annotations

#### 4. **MinIO Object Storage** (`circular-detector-minio`)
- **Ports**:
  - 9000 (API)
  - 9001 (Console)
- **Purpose**: Artifact storage (images, masks, visualizations)
- **Features**: S3-compatible object storage

### Monitoring & Observability

#### 5. **Prometheus** (`circular-detector-prometheus`)
- **Port**: 9090
- **Purpose**: Metrics collection and alerting
- **Metrics**: HTTP request rates, latency, error rates

#### 6. **Loki** (`circular-detector-loki`)
- **Port**: 3100
- **Purpose**: Log aggregation
- **Features**: Centralized log storage and querying

#### 7. **Promtail**
- **Purpose**: Log shipper for Loki
- **Function**: Collects logs from application and forwards to Loki

#### 8. **Grafana** (`circular-detector-grafana`)
- **Port**: 3000
- **Purpose**: Metrics and logs visualization
- **Features**: 
  - Pre-configured dashboards
  - Log exploration
  - Alerting

## 📁 Project Structure

```
circle-detection-service/
├── src/
│   └── circular_detector/
│       ├── clients/              # External service clients
│       │   ├── s3_client.py      # MinIO/S3 client
│       │   ├── triton_client.py  # Triton inference client
│       │   └── database.py       # PostgreSQL client
│       ├── config/               # Configuration
│       │   ├── settings.py       # Application settings
│       │   └── logging.py        # Logging configuration
│       ├── models/               # Data models
│       │   ├── schemas.py        # Pydantic schemas
│       │   ├── tables.py         # SQLAlchemy models
│       │   └── storages.py       # Storage mode enum
│       ├── routers/              # API endpoints
│       │   ├── health.py         # Health check endpoints
│       │   ├── upload.py         # Image upload endpoints
│       │   └── detection.py      # Detection endpoints
│       ├── storage/               # Storage abstraction
│       │   ├── manager.py        # Unified storage manager
│       │   ├── local.py         # Local filesystem adapter
│       │   └── s3_adapter.py    # S3 storage adapter
│       ├── utilities/            # Helper functions
│       │   └── visualization.py  # Image visualization utilities
│       └── service.py            # FastAPI application factory
├── training/                     # Model training pipeline
│   ├── yolo.py                  # YOLOv8 training script
│   └── artifacts/               # Training artifacts (W&B)
├── model_repository/             # Triton model repository
│   └── detector/                # Model configuration
├── data/                         # Dataset versioning
│   └── v1/                      # Dataset version 1
│       ├── train/               # Training split
│       ├── val/                 # Validation split
│       └── test/                # Test split
├── docker-compose.yml           # Docker Compose configuration
├── Dockerfile                   # API service Dockerfile
├── Dockerfile.triton            # Triton Dockerfile
├── Makefile                     # Build and run commands
├── pyproject.toml              # Python dependencies
├── prometheus.yml              # Prometheus configuration
├── loki-config.yaml            # Loki configuration
└── promtail-config.yaml        # Promtail configuration
```

## 🚀 Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.10+
- [uv](https://github.com/astral-sh/uv) package manager
- NVIDIA GPU with CUDA (for Triton GPU support)
- NVIDIA Container Toolkit (for GPU support in Docker)

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd circle-detection-service
```

2. **Install dependencies**
```bash
make install
# or
uv sync
```

3. **Start all services**
```bash
make start
# or
make run  # Starts dependencies and API
```

The API will be available at `http://localhost:8000`

### Using Makefile

```bash
# Start all services
make start

# Start only API (auto-starts dependencies)
make run

# Start individual services
make triton-start
make postgres-start
make minio-start
make monitoring-start  # Loki + Grafana
make metrics-start     # Prometheus

# Stop services
make stop              # Stop containers (keep them)
make down              # Stop and remove containers

# View logs
docker-compose logs -f circular-detector

# Run tests
make test
```

## 📡 API Endpoints

### Health & Monitoring
- `GET /health` - Service health check
- `GET /ready` - Readiness check with dependencies
- `GET /metrics` - Prometheus metrics
- `GET /swagger` - Swagger UI documentation

### Image Management
- `POST /api/v1/images/upload` - Upload image and get image_id
- `GET /api/v1/images/{image_id}/info` - Get image metadata

### Detection
- `POST /api/v1/images/{image_id}/detect` - Detect circular objects in image
- `GET /api/v1/images/{image_id}/objects` - List all detected objects for image
- `GET /api/v1/objects/{object_id}` - Get object details (bbox, centroid, radius)
- `GET /api/v1/images/{image_id}/visualization` - Get annotated image with detections
- `GET /api/v1/images/{image_id}/mask` - Get binary mask of detected objects
- `GET /api/v1/images/{image_id}/overlay` - Get overlay image (original + mask)
- `POST /api/v1/images/detect-and-overlay` - Upload, detect and return overlay in one request

## 🔧 Configuration

Configuration is managed through environment variables and `.env` file:

```bash
# .env
POSTGRES_USER=circular_detector
POSTGRES_PASSWORD=circular_detector_pass
POSTGRES_DB=circular_detector_db
POSTGRES_PORT=5432
```

## 🔐 Default Credentials

The following are the default credentials for services (as defined in `docker-compose.yml`):

### Grafana
- **URL**: http://localhost:3000
- **Username**: `admin`
- **Password**: `admin`

### PostgreSQL
- **Host**: `localhost`
- **Port**: `5432`
- **Username**: `circular_detector`
- **Password**: `circular_detector_pass`
- **Database**: `circular_detector_db`

### MinIO
- **API Endpoint**: http://localhost:9000
- **Console**: http://localhost:9001
- **Root User**: `minioadmin`
- **Root Password**: `minioadmin`

> **Note**: These credentials can be overridden by setting environment variables in `.env` file or directly in `docker-compose.yml`.

## 🧪 Model Training

The project includes a complete training pipeline with Weights & Biases integration:

```bash
cd training

# Train YOLOv8-Segmentation model
python train_simple.py \
  --dataset-dir ../data/v1 \
  --model-size n \
  --epochs 100 \
  --batch-size 16

# Evaluate only
python train_simple.py \
  --skip-train \
  --weights path/to/best.pt
```

Training features:
- Automatic dataset versioning (`data/v1`, `data/v2`, etc.)
- COCO to YOLO format conversion
- Weights & Biases experiment tracking
- Model artifact management
- Comprehensive evaluation metrics

## 📊 Monitoring & Observability

### Prometheus Metrics

Access metrics at `http://localhost:9090`:
- Request rates
- Response times
- Error rates
- Active connections

### Grafana Dashboards

Access Grafana at `http://localhost:3000`:
- Default credentials: `admin` / `admin`
- Pre-configured dashboards for:
  - API metrics
  - Log exploration
  - System health

### Logs

Logs are collected by Promtail and stored in Loki:
- View logs in Grafana Logs panel
- Query logs using LogQL
- Access Loki directly at `http://localhost:3100`

## 🗄️ Storage Architecture

The service uses a unified storage abstraction:

- **Storage Manager**: Facade pattern for storage operations
- **S3 Adapter**: MinIO/S3 storage adapter
- **Local Adapter**: Local filesystem fallback

Storage is organized by type:
- `images/` - Uploaded images
- `masks/` - Segmentation masks
- `visualizations/` - Detection visualizations
- `overlays/` - Overlay images

## 🔐 Security

- CORS middleware enabled
- Environment-based configuration
- Secure credential management
- Health check endpoints for orchestration

## 🧩 Development

### Code Quality

```bash
# Format code
make format

# Lint code
make lint
```

### Testing

```bash
# Run all tests
make test

# Run specific test stages
make test-stage1
make test-stage2
```

## 📚 Technology Stack

### Core
- **FastAPI**: Modern Python web framework
- **Uvicorn**: ASGI server
- **Pydantic**: Data validation
- **SQLAlchemy**: ORM for PostgreSQL

### ML/AI
- **YOLOv8**: Object detection model
- **Triton Inference Server**: Model serving
- **ONNX**: Model format
- **TensorRT**: Model format
- **Weights & Biases**: Experiment tracking

### Infrastructure
- **PostgreSQL**: Relational database
- **MinIO**: S3-compatible object storage
- **Docker Compose**: Container orchestration

### Observability
- **Prometheus**: Metrics collection
- **Loki**: Log aggregation
- **Grafana**: Visualization
- **Promtail**: Log shipper


## 🔗 Links

- **API Documentation (Swagger)**: http://localhost:8000/swagger
- **Grafana**: http://localhost:3000
- **Prometheus**: http://localhost:9090
- **MinIO Console**: http://localhost:9001
- **Loki**: http://localhost:3100

