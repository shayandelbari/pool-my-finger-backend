"""The LLM worker: runs queued model calls within quota (see ARCHITECTURE.md).

It knows nothing about pools or plans. Producers (the scraper, later the plan generator)
register a job kind and enqueue jobs; the worker claims them, calls the model, checks
the answer's shape and writes it back to the job row.

Layout:
    kinds.py    the registry: kind name -> prompt builder, response schema, models   (pure)
    client.py   the model client interface, the Gemini client and a fake for tests
    queue.py    database: enqueue, claim, complete, retry          } together these are
    quota.py    database: per-budget daily request counts          } this component's store
    worker.py   run_job / run_batch: the only code that ties the above together
    status.py   health rules                                                         (pure)
    service.py  entry points shared by the CLI, the API and (later) an admin panel
    __main__.py the command line: `uv run python -m app.llm --help`

Unlike other service code, the worker commits as it goes: a claim or a quota reservation
has to be visible to other workers before the slow model call starts.
"""
