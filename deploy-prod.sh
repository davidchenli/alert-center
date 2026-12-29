gcloud container clusters get-credentials sre-sysb-testdev-cluster --region asia-east1 --project gcp-20261001-001

gcloud auth configure-docker asia-east1-docker.pkg.dev --quiet
docker build --platform linux/amd64 \
  -t asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest .
docker run --rm --entrypoint /bin/sh \
  asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest \
  -c "test -f /usr/src/app/main.py && echo OK"

docker push asia-east1-docker.pkg.dev/gcp-20261001-001/common/python-monitor:test-latest

gcloud container clusters get-credentials sre-sysb-testdev-cluster --region asia-east1 --project gcp-20261001-001
gcloud auth print-access-token | helm registry login -u oauth2accesstoken --password-stdin https://asia-east1-docker.pkg.dev
helm upgrade --install monitor-center oci://asia-east1-docker.pkg.dev/gcp-20261001-001/common/generic-deployment --version 0.0.1 -f helm_values/test.yml --namespace monitor