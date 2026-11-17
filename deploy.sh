#gcloud auth configure-docker asia-east1-docker.pkg.dev
#docker build -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:test-latest .
#docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:test-latest
#gcloud run deploy monitor-alert-center \
#  --image=asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:test-latest \
#  --region=asia-east1 \
#  --port=8000 \
#  --allow-unauthenticated \
#  --project=gcp-20261001-001 \
#  --min-instances=1 \
#  --no-cpu-throttling


#docker build -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:staging-latest .
#docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:staging-latest
#gcloud run deploy monitor-alert-center \
#  --image=asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:staging-latest \
#  --region=asia-east1 \
#  --port=8000 \
#  --allow-unauthenticated \
#  --project=gcp-20261001-002 \
#  --min-instances=1 \
#  --no-cpu-throttling

#gcloud auth configure-docker asia-east1-docker.pkg.dev
#docker build -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:prod-latest .
#docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:prod-latest
#gcloud run deploy monitor-alert-center \
#  --image=asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:prod-latest \
#  --region=asia-east1 \
#  --port=8000 \
#  --allow-unauthenticated \
#  --project=gcp-20261001-003 \
#  --min-instances=1 \
#  --no-cpu-throttling

#docker run -d --name monitor-alert-center -p 8000:8000 -v ~/.config/gcloud:/root/.config/gcloud  -e GOOGLE_APPLICATION_CREDENTIALS=/root/.config/gcloud/application_default_credentials.json asia-east1-docker.pkg.dev/gcp-20261001-001/common/monitor-alert-center:latest