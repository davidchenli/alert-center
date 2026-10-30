docker build -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:latest .
#docker run -d --name monitor-alert-center -p 8000:8000 -v ~/.config/gcloud:/root/.config/gcloud  -e GOOGLE_APPLICATION_CREDENTIALS=/root/.config/gcloud/application_default_credentials.json asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:latest


gcloud auth configure-docker asia-east1-docker.pkg.dev
docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:latest



gcloud run deploy monitor-alert-center \
  --image=asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:latest \
  --region=asia-east1 \
  --port=8000 \
  --allow-unauthenticated \
  --project=gcp-20261001-001 \
  --min-instances=1 \
  --no-cpu-throttling