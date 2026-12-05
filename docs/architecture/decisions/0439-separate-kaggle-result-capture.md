# ADR 0439: Separate Kaggle result capture from provider lifecycle

`KaggleBackend` owned submission, reconciliation, observation, output download,
result validation, and Hugging Face artifact publication. Output capture is a
separate cohesive responsibility with its own file bounds, checksum checks,
result envelope, and optional artifact-store interaction.

Move that responsibility to `KaggleResultCapture`. Keep the existing
`KaggleBackend.capture(handle)` entry point and provider lifecycle unchanged;
the backend composes the result-capture module with its existing command and
inspection boundaries. The result-capture module does not own submission or
provider state transitions.
