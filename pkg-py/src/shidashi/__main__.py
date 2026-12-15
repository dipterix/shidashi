"""``python -m shidashi``: the shidashi command line."""

from ._cli import main

# The guard matters: `run --reload` starts the server in a spawned process
# that imports this file again
if __name__ == "__main__":
    raise SystemExit(main())
