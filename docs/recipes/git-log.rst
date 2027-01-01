**********************************************************************
git-log
**********************************************************************

----------------------------------------------------------------------
Showing HEAD commit logs
----------------------------------------------------------------------

======================================================================
Show HEAD commit
======================================================================

.. code-block:: bash

    $ git log -1

.. code-block:: python

    >>> commit = repo[repo.head.target]
    >>> commit.message
    'commit message'

======================================================================
Traverse commit history
======================================================================

.. code-block:: bash

    $ git log

.. code-block:: python

    >>> last = repo[repo.head.target]
    >>> for commit in repo.walk(last.id, pygit2.enums.SortMode.TIME):
    >>>     print(commit.message) # or some other operation

======================================================================
Show trailers from the last commit
======================================================================

.. code-block:: bash

    $ git log --format='%(trailers:key=Bug)'

.. code-block:: python

    >>> last = repo[repo.head.target]
    >>> for commit in repo.walk(last.id, pygit2.enums.SortMode.TIME):
    >>>     print(dict(commit.message_trailers_list).get('Bug'))

Use ``message_trailers_list`` to get every occurrence of a repeated trailer in
message order.

.. code-block:: python

    >>> commit = repo[repo.head.target]
    >>> [value for key, value in commit.message_trailers_list if key == 'Signed-off-by']
    ['Alice <alice@example.com>', 'Bob <bob@example.com>']


----------------------------------------------------------------------
References
----------------------------------------------------------------------

- git-log_.

- `libgit2 discussion about walker behavior
  <https://github.com/libgit2/libgit2/issues/3041>`_. Note that the libgit2's
  walker functions differently than ``git-log`` in some ways.

.. _git-log: https://www.kernel.org/pub/software/scm/git/docs/git-log.html
