"""Unified CLI for Mail Butler."""

import argparse
import sys

from mail_butler import __version__


def main() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="mail-butler",
        description="AI Email Butler - 智能邮件管家",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # fetch command
    fetch_parser = subparsers.add_parser("fetch", help="从 IMAP 服务器拉取邮件")
    fetch_parser.add_argument(
        "-n", "--limit", type=int, default=10, help="拉取邮件数量 (默认: 10)"
    )

    # ingest command
    ingest_parser = subparsers.add_parser("ingest", help="将邮件写入知识图谱")
    ingest_parser.add_argument(
        "-n", "--limit", type=int, default=10, help="入库邮件数量 (默认: 10)"
    )
    ingest_parser.add_argument(
        "--force", action="store_true", help="强制重新入库"
    )

    # ask command
    ask_parser = subparsers.add_parser("ask", help="向邮件知识库提问")
    ask_parser.add_argument("query", nargs="+", help="问题内容")
    ask_parser.add_argument(
        "-k", "--limit", type=int, default=5, help="检索结果数量 (默认: 5)"
    )
    ask_parser.add_argument(
        "--no-agent", action="store_true", help="仅检索，不生成回答"
    )

    # cleanup command
    subparsers.add_parser("cleanup", help="清理图数据库和状态")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    if args.command == "fetch":
        from mail_butler.commands.fetch import run
        run(limit=args.limit)
    elif args.command == "ingest":
        from mail_butler.commands.ingest import run
        run(limit=args.limit, force=args.force)
    elif args.command == "ask":
        from mail_butler.commands.ask import run
        run(query=" ".join(args.query), limit=args.limit, use_agent=not args.no_agent)
    elif args.command == "cleanup":
        from mail_butler.commands.cleanup import run
        run()


if __name__ == "__main__":
    main()
