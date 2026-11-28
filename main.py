"""TidyFolder entry point: GUI without arguments, CLI otherwise."""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 1:
        from tidyfolder.cli import main as cli_main
        raise SystemExit(cli_main())
    from tidyfolder.gui import main as gui_main
    gui_main()
