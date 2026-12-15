"""`insightex graph-eval`: the ADR-0059 canonicaliser comparison (M8 Session 4). See insightex.graph.eval.

    insightex graph-eval run --lecture ID --arm {0,A,B,C} --out DIR [--extraction FILE]
    insightex graph-eval config-hash     the sha256 of graph.canonicaliser as configured (decision 5)

Prints counts, hashes and costs only, never labels. Exit 0 ok, 2 refused, 1 internal error.
"""

from __future__ import annotations

import argparse
import sys
from contextlib import nullcontext
from pathlib import Path

from insightex.core.config import ConfigError, Settings, load_settings
from insightex.extract.calls import ModelClient, OllamaModelClient
from insightex.extract.prompts import PromptNotFrozen
from insightex.graph import eval as ev
from insightex.graph.config import canonicaliser_sha256
from insightex.jobs.gpu_lease import GpuBusy, GpuUnavailable
from insightex.llm.ollama_client import OllamaError


def lease_factory(settings: Settings):
    if not settings.gpu.lease_enabled:
        return lambda purpose: nullcontext()
    from insightex.jobs.gpu_lease import FileGpuLease

    lease = FileGpuLease(settings)
    return lambda purpose: lease.exclusive(purpose, settings.graph.eval.lease_timeout_s)


def make_context(settings: Settings, client: ModelClient | None = None) -> ev.EvalContext:
    def factory(s: Settings) -> ModelClient:
        return client or OllamaModelClient(s, keep_alive=s.extract.stage.keep_alive)

    return ev.EvalContext(settings=settings, client_factory=factory, lease=lease_factory(settings),
                          tag_exists=ev.git_tag_exists, encoder_factory=lambda s: ev.make_encoder(s))


def _run(settings: Settings, args: argparse.Namespace, ctx: ev.EvalContext | None = None) -> int:
    ctx = ctx or make_context(settings)
    record = ev.run(ctx, args.lecture, args.arm, Path(args.out), Path(args.extraction) if args.extraction else None)
    print(f"arm {record['arm']}: items {record['runs'][0]['items'] if record['runs'] else 0}, "
          f"units after arm A {record['units_after_arm_a']}, configurations {len(record['runs'])}")
    for r in record["runs"]:
        params = ", ".join(f"{k} {v}" for k, v in r["params"].items()) or "-"
        print(f"  {r['file']}: {params}; nodes {r['nodes']}, merged away {r['merged_away']}, "
              f"long aliases dropped {r['dropped_long_aliases']}, shared aliases dropped "
              f"{r['dropped_shared_aliases']}, non-Latin labels {r['non_latin_labels']}")
    if "confirm" in record:
        cf = record["confirm"]
        print(f"  candidates {record['candidates']['total']} ({record['candidates']['initials']} by initials); "
              f"calls {cf['calls']} ({cf['cache_hits']} from cache), retried {cf['retried']}, failed {cf['failed']}, "
              f"confirmed {cf['confirmed']}")
    print(f"wall {record['cost']['wall_s']} s; wrote {args.out}")
    return 0


def main(argv: list[str], ctx: ev.EvalContext | None = None) -> int:
    parser = argparse.ArgumentParser(prog="insightex graph-eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("run", help="run one arm (or its grid) on a lecture and write nodes files")
    p.add_argument("--lecture", required=True, help="workspace id")
    p.add_argument("--arm", required=True, choices=ev.ARMS)
    p.add_argument("--out", required=True, help="run directory (must not hold a run)")
    p.add_argument("--extraction", help="extraction.json to use instead of the lecture's published extract stage")
    sub.add_parser("config-hash", help="print the sha256 of graph.canonicaliser")
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
        if args.action == "config-hash":
            print(canonicaliser_sha256(settings.graph.canonicaliser))
            return 0
        return _run(settings, args, ctx)
    except (ev.EvalRefused, PromptNotFrozen, ConfigError, GpuBusy, GpuUnavailable) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except OllamaError as e:
        print(f"Ollama error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
