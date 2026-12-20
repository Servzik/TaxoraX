# Optional local AI extraction

The default app needs no LLM. It reads structured templates and a small set of exact PDF/text labels. Python Decimal calculates all tax.

An optional Ollama adapter is implemented for unfamiliar **text-based PDF and TXT** reports. It is disabled until configured. No model has been installed or benchmarked as part of this build. Tests use synthetic model responses, not live inference.

## Setup

Install Ollama from its official distribution and download a local GGUF-backed text model appropriate to your available RAM/VRAM. Installation and model download require internet once. The app never downloads models or signs into a provider.

Exit an already running Ollama service before starting your local-only instance. In a PowerShell terminal:

```powershell
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama serve
```

In the app's separate terminal, substitute the exact installed model name shown by `ollama list`:

```powershell
$env:ITR_LOCAL_LLM_ENABLED = '1'
$env:ITR_LOCAL_LLM_MODEL = 'YOUR_INSTALLED_LOCAL_MODEL'
.\run.ps1
```

Select **Documents > Import format > Local AI** for each desired import. Standard imports never fall back silently to AI. Restart without these variables to disable the adapter.

The adapter connects only to the literal loopback address 127.0.0.1:11434, ignores proxy settings, refuses redirects and remote-model metadata, and checks for local GGUF model metadata before sending document text. A modified or misconfigured model server remains outside the app's security boundary; run Ollama with cloud disabled and, for an additional offline check, disconnect internet before importing.

## Scope and review

- Maximum 40 pages, 24,000 extracted characters and 50 suggestions. Oversized text fails rather than being silently truncated.
- Every suggestion must cite an exact source quote and numeric token; evidence is checked deterministically. This proves the token exists, **not** that its meaning/category is correct.
- Suggestions remain unconfirmed. TDS/TCS are staged as comparison observations to reduce duplicate claims.
- No FX conversion, rates, rule changes, expense eligibility decisions or tax calculations are delegated to the model.
- Documents mentioning foreign currency are refused by this first adapter. Enter reviewed INR values and conversion evidence manually.
- Scanned PDFs/images need an OCR stage, which is not implemented. No image files are sent to the model.
- No cloud provider fallback, tool execution, browsing or shell access is exposed to the model. Document instructions are treated as untrusted text.
- Model omissions and double counting still require human review. Never mark intake complete just because extraction succeeded.

Sources: [Ollama local-only configuration](https://docs.ollama.com/faq), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs). Read on 27 September 2026.
