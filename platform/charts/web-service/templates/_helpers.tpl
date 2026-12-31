{{- define "web-service.selector" -}}
app.kubernetes.io/part-of: {{ .root.Release.Name }}
app.kubernetes.io/name: {{ .name }}
{{- end }}

{{- define "web-service.labels" -}}
{{ include "web-service.selector" . }}
app.kubernetes.io/managed-by: software-factory
{{- end }}

{{/* The Service that reaches only the new version while a release is judged. */}}
{{- define "web-service.candidate" -}}
{{ .name }}-{{ eq .component.strategy "canary" | ternary "canary" "preview" }}
{{- end }}

{{- define "web-service.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: [ALL] }
{{- end }}
