FROM golang:1.27-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /dinner-clock .

FROM scratch
COPY --from=build /dinner-clock /dinner-clock
USER 65532
ENTRYPOINT ["/dinner-clock"]
