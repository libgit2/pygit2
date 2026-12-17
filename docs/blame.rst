**********************************************************************
Blame
**********************************************************************

.. contents::


.. automethod:: pygit2.Repository.blame


The Blame type
==============

.. autoclass:: pygit2.Blame
   :members: for_line
   :special-members: __iter__, __len__, __getitem__


The BlameHunk type
==================

Attributes:

.. autoattribute:: pygit2.BlameHunk.lines_in_hunk
.. autoattribute:: pygit2.BlameHunk.final_commit_id
.. autoattribute:: pygit2.BlameHunk.final_start_line_number
.. autoattribute:: pygit2.BlameHunk.orig_commit_id
.. autoattribute:: pygit2.BlameHunk.orig_path
.. autoattribute:: pygit2.BlameHunk.orig_start_line_number
.. autoattribute:: pygit2.BlameHunk.boundary

Getters:

.. autoattribute:: pygit2.BlameHunk.final_committer
.. autoattribute:: pygit2.BlameHunk.orig_committer


Constants
=========

.. py:data:: enums.BlameFlag.NORMAL
.. py:data:: enums.BlameFlag.TRACK_COPIES_SAME_FILE
.. py:data:: enums.BlameFlag.TRACK_COPIES_SAME_COMMIT_MOVES
.. py:data:: enums.BlameFlag.TRACK_COPIES_SAME_COMMIT_COPIES
.. py:data:: enums.BlameFlag.TRACK_COPIES_ANY_COMMIT_COPIES
.. py:data:: enums.BlameFlag.FIRST_PARENT
.. py:data:: enums.BlameFlag.USE_MAILMAP
.. py:data:: enums.BlameFlag.IGNORE_WHITESPACE
