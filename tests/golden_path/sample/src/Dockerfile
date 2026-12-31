FROM golang:1.27-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /src
COPY . .
ARG VERSION=dev FAULT=
RUN CGO_ENABLED=0 go build -ldflags "-s -w -X main.version=$VERSION -X main.fault=$FAULT" -o /sample .

FROM scratch
COPY --from=build /sample /sample
USER 65532
ENTRYPOINT ["/sample"]
