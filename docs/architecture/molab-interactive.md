# molab interactive notebooks and GPU Control

The user identified marimo's hosted molab notebooks as a possible free GPU
resource. This document records the supported boundary, not a new provider or a
claim that GPU Control can submit to it.

- molab is intended for interactive marimo notebooks. Its published
  [restrictions](https://molab.marimo.io/pages/molab/restrictions) prohibit
  exposing its compute to outside traffic and list non-interactive notebook
  jobs among uses that can be terminated. Do not route GPU Control jobs to
  molab, wrap molab as a remote execution API, or proxy its resources.
- marimo documents [pairing a coding agent](https://docs.marimo.io/guides/generate_with_ai/marimo_pair/)
  with a running molab notebook through its supported `marimo pair` flow.
  This can support an interactive research notebook, but it does not establish
  unattended ChatGPT MCP execution, job recovery, or central run tracking.
- The official [molab guide](https://docs.marimo.io/guides/molab/) says notebooks
  are public but undiscoverable by default. Treat notebook code and visible
  outputs as public; do not place credentials, private source, or private data in
  them. A link is not an access-control boundary.
- [Remote storage](https://marimo.io/blog/drive-storage) supports Google Drive,
  Hugging Face, and object stores, but connecting a user's account or exposing
  stored objects must follow that provider's authentication and visibility
  rules. Ordinary runtime files are not automatically durable. Verify any
  checkpoint by reading the saved object and computing its checksum.
- The currently advertised GPU and free access are service offers, not reserved
  capacity or a promise of perpetual availability. Verify the account's current
  terms and actual device before an interactive experiment.

No molab account, notebook, credential, runtime, or remote-storage connection
was created by this review. GPU Control continues to use its existing provider
routes; Kaggle, Hugging Face, and RunPod owner-repository acceptance remains
separate and incomplete.
