"""One-shot paper intents and supervisory polling. Default is local inspection only."""

import argparse
import json
import time

from . import DEFAULT, OMS, Suspended, monitor, request_stop


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action",
        choices=["rebalance", "watch", "status", "order", "cancel", "stop"],
        nargs="?",
        default="status",
    )
    cli.add_argument("--paper", action="store_true")
    cli.add_argument("--db", default=DEFAULT)
    cli.add_argument("--intent-id")
    cli.add_argument("--data")
    cli.add_argument("--symbol")
    cli.add_argument("--shares", type=int)
    cli.add_argument("--client-id")
    args = cli.parse_args(argv)
    if args.action == "stop":
        request_stop(args.db)
    if not args.paper:
        if args.action not in ("status", "stop"):
            cli.error("offline inspection only")
        print(json.dumps({"offline_snapshot": monitor(args.db)}))
        return
    if args.action == "order" and not (args.intent_id and args.symbol and args.shares):
        cli.error("order requires --intent-id --symbol --shares")
    if args.action == "cancel" and not args.client_id:
        cli.error("cancel requires --client-id")
    if args.action == "rebalance" and not args.data:
        cli.error("rebalance requires --data")
    from .alpaca import AlpacaPaper

    try:
        broker = AlpacaPaper(paper=args.paper)
    except Exception:
        cli.error("paper authorization, configuration or credentials missing")
    try:
        oms = OMS(broker, args.db)
        if args.action == "watch":
            while True:
                try:
                    result = oms.refresh()
                    print(
                        json.dumps(
                            {
                                "as_of": result["as_of"],
                                "halted": result["halted"],
                                "reconciled": result["reconciled"],
                                "risk": result["risk"],
                            }
                        ),
                        flush=True,
                    )
                except Suspended:
                    print(json.dumps({"reconciled": False, "error": "suspended"}), flush=True)
                time.sleep(10)
        elif args.action == "rebalance":
            from .rebalance import rebalance

            print(json.dumps(rebalance(oms, args.data)))
        elif args.action == "order":
            print(json.dumps(oms.order(args.intent_id, args.symbol, args.shares)))
        elif args.action == "cancel":
            print(json.dumps(oms.cancel(args.client_id)))
        else:
            print(json.dumps(oms.refresh()))
    except Exception:
        cli.error("paper action failed, reconcile status before continuing")
    finally:
        broker.close()


if __name__ == "__main__":
    main()
