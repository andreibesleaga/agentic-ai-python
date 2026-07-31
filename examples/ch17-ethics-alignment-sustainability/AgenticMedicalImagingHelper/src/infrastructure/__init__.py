"""Infrastructure layer: the file scanner, the Gemini vision client and the
report writer.

Everything that touches the disk, the network or the environment lives here.
It depends on `domain`; `domain` never depends on it.
"""
