"""Local read-only tool bindings and CLI for durable laboratory plans."""
import argparse
import json
import re
from pathlib import Path

from rc576_memory import SkillStore
from rc58_api import object_pairs, science_request
from rc59_research import load_corpus
from rc_agent import MAX_PLAN_BYTES, PlanExecutor, Tool
from rc_agent_planner import propose


def tool_registry(corpus=None, store=None):
    tools = {
        "science_exact": Tool("science", lambda args: science_request(args, bounded=False)),
        "science_bounded": Tool("science", lambda args: science_request(args, bounded=True)),
    }
    if corpus is not None:
        def research(args):
            if not {"query"} <= set(args) <= {"query", "limit"}:
                raise ValueError("invalid research arguments")
            return corpus.search(args["query"], limit=args.get("limit", 3))

        tools["research_search"] = Tool("research", research)
    if store is not None:
        def skill(args):
            if set(args) != {"id"} or not re.fullmatch(r"[a-f0-9]{64}", args["id"]):
                raise ValueError("invalid skill identifier")
            record = store.retrieve(args["id"])
            if record is None:
                return {"status": "not_found"}
            return {"status": "verified_skill", "skill": record.as_dict()}

        tools["skill_read"] = Tool("memory", skill)
    return tools


def read_plan(path):
    with path.open("rb") as file:
        raw = file.read(MAX_PLAN_BYTES + 1)
    if len(raw) > MAX_PLAN_BYTES:
        raise ValueError("plan exceeds size limit")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=object_pairs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--scope", action="append", choices=("science", "research", "memory"), required=True)
    parser.add_argument("--source", action="append", type=Path)
    parser.add_argument("--skills", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    proposal = commands.add_parser("propose")
    proposal.add_argument("goal")
    submit = commands.add_parser("submit")
    submit.add_argument("plan", type=Path)
    for command in ("advance", "inspect"):
        subparser = commands.add_parser(command)
        subparser.add_argument("id")
        if command == "advance":
            subparser.add_argument("--steps", type=int, default=8)
    args = parser.parse_args()
    corpus = load_corpus(args.source) if args.source else None
    store = SkillStore(args.skills) if args.skills else None
    tools = tool_registry(corpus, store)
    if args.command == "propose":
        plan = propose(args.goal, tools, args.scope)
        print(json.dumps(plan if plan is not None else {"status": "abstained"}, indent=2))
        return
    executor = PlanExecutor(args.database, tools)
    if args.command == "submit":
        result = {"id": executor.submit(args.owner, read_plan(args.plan), args.scope)}
    elif args.command == "advance":
        result = executor.advance(args.id, args.owner, args.scope, max_steps=args.steps)
    else:
        result = executor.inspect(args.id, args.owner, args.scope)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
