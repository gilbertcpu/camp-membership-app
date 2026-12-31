{{- define "camp.labels" -}}
app.kubernetes.io/part-of: camp-membership
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "camp.tag" -}}
{{- required "Isi image.tag dengan tag dari pipeline, misalnya sha-<commit>" .Values.image.tag -}}
{{- end }}

{{- define "camp.podSecurity" -}}
runAsNonRoot: true
seccompProfile: { type: RuntimeDefault }
{{- end }}

{{- define "camp.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: [ALL] }
{{- end }}

{{/* Variabel yang dipakai API, worker, dan migrasi. $(NAMA) diisi oleh Kubernetes. */}}
{{- define "camp.apiEnv" -}}
- name: POSTGRES_PASSWORD
  valueFrom: { secretKeyRef: { name: {{ .Values.secretName }}, key: POSTGRES_PASSWORD } }
- name: DATABASE_URL
  value: postgresql+psycopg://camp:$(POSTGRES_PASSWORD)@camp-db:5432/camp
- name: SECRET_KEY
  valueFrom: { secretKeyRef: { name: {{ .Values.secretName }}, key: SECRET_KEY } }
- name: PAYMENT_WEBHOOK_SECRET
  valueFrom: { secretKeyRef: { name: {{ .Values.secretName }}, key: PAYMENT_WEBHOOK_SECRET } }
{{- end }}

{{/*
Pod baru menunggu sampai Job migrasi selesai, supaya kode baru tidak memakai tabel lama.
"Can't locate revision" artinya database lebih baru dari kode, yaitu saat kembali ke versi lama.
Pod boleh jalan, karena itu migrasi harus selalu tetap cocok dengan kode satu versi sebelumnya.
*/}}
{{- define "camp.waitForMigration" -}}
- name: tunggu-migrasi
  image: {{ .Values.image.repository }}/api:{{ include "camp.tag" . }}
  imagePullPolicy: {{ .Values.image.pullPolicy }}
  command:
    - sh
    - -c
    - |
      until alembic current --check-heads >/dev/null 2>&1 ||
        alembic current 2>&1 | grep -q "Can't locate revision"; do
        sleep 2
      done
  env: {{- include "camp.apiEnv" . | nindent 4 }}
  securityContext: {{- include "camp.containerSecurity" . | nindent 4 }}
  resources:
    requests: { cpu: 25m, memory: 96Mi }
    limits: { memory: 256Mi }
{{- end }}
