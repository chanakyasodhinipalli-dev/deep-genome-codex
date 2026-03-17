{{/*
Expand the name of the chart.
*/}}
{{- define "deep-genome.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
*/}}
{{- define "deep-genome.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "deep-genome.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "deep-genome.labels" -}}
helm.sh/chart: {{ include "deep-genome.chart" . }}
{{ include "deep-genome.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: deep-genome-codex
{{- end }}

{{/*
Selector labels
*/}}
{{- define "deep-genome.selectorLabels" -}}
app.kubernetes.io/name: {{ include "deep-genome.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Service selector labels (parameterized by service name)
*/}}
{{- define "deep-genome.serviceSelectorLabels" -}}
app.kubernetes.io/name: {{ . }}
app.kubernetes.io/part-of: deep-genome-codex
{{- end }}

{{/*
Service labels (parameterized by service name)
*/}}
{{- define "deep-genome.serviceLabels" -}}
app.kubernetes.io/name: {{ .name }}
app.kubernetes.io/part-of: deep-genome-codex
app.kubernetes.io/component: backend
app.kubernetes.io/version: {{ .appVersion | quote }}
app.kubernetes.io/managed-by: helm
{{- end }}

{{/*
Database URL construction
*/}}
{{- define "deep-genome.databaseUrl" -}}
postgresql+asyncpg://{{ .Values.database.username }}:{{ .Values.database.password }}@{{ .Values.database.host }}:{{ .Values.database.port }}/{{ .Values.database.name }}?sslmode={{ .Values.database.sslMode }}
{{- end }}

{{/*
Redis URL construction
*/}}
{{- define "deep-genome.redisUrl" -}}
{{- if .Values.redis.password }}
redis://:{{ .Values.redis.password }}@{{ .Values.redis.host }}:{{ .Values.redis.port }}/{{ .Values.redis.db }}
{{- else }}
redis://{{ .Values.redis.host }}:{{ .Values.redis.port }}/{{ .Values.redis.db }}
{{- end }}
{{- end }}

{{/*
Qdrant URL construction
*/}}
{{- define "deep-genome.qdrantUrl" -}}
{{- if .Values.qdrant.tls }}
https://{{ .Values.qdrant.host }}:{{ .Values.qdrant.port }}
{{- else }}
http://{{ .Values.qdrant.host }}:{{ .Values.qdrant.port }}
{{- end }}
{{- end }}

{{/*
Elasticsearch URL construction
*/}}
{{- define "deep-genome.elasticsearchUrl" -}}
{{- if .Values.elasticsearch.tls }}
https://{{ .Values.elasticsearch.host }}:{{ .Values.elasticsearch.port }}
{{- else }}
http://{{ .Values.elasticsearch.host }}:{{ .Values.elasticsearch.port }}
{{- end }}
{{- end }}

{{/*
Service account name
*/}}
{{- define "deep-genome.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "deep-genome.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
Namespace
*/}}
{{- define "deep-genome.namespace" -}}
{{- default .Release.Namespace .Values.global.namespace }}
{{- end }}
