"""The queue of pasted postings: job folders on disk, their states, and running one.

Plain code beside ``service/``, not inside the TUI, so the queue's rules are
unit-tested with no screen and step 4's inbox can add jobs the same way. Like
``service/``, it takes loaded objects and prints nothing.
"""
