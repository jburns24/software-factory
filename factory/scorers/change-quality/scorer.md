---
name: Change quality
stages: [implement]
labels:
  - { value: mergeable, score: 1.0, description: "Meets the criteria, small, tested, no rework needed." }
  - { value: rework, score: 0.4, description: "Right direction, but review found a blocking issue." }
  - { value: reject, score: 0.0, description: "Wrong, untested, or out of scope." }
passingScore: 0.8
samplingRate: 100
---
Judge the pull request as a strict maintainer. Use the CI results and the diff as evidence, not the author's summary.
