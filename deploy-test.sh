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

cloud auth configure-docker asia-east1-docker.pkg.dev --quiet
docker build --platform linux/amd64 \
  -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest .
docker run --rm --entrypoint /bin/sh \
  asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest \
  -c "test -f /usr/src/app/main.py && echo OK"

docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest

gcloud container clusters get-credentials sre-sysb-testdev-cluster --region asia-east1 --project gcp-20261001-001
gcloud auth print-access-token | helm registry login -u oauth2accesstoken --password-stdin https://asia-east1-docker.pkg.dev
helm upgrade --install monitor-center oci://asia-east1-docker.pkg.dev/gcp-20261001-001/common/generic-deployment --version 0.0.1 -f helm_values/test.yml --namespace monitor