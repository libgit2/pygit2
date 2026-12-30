**********************************************************************
git-cherry-pick
**********************************************************************

The convenient way to cherry-pick a commit is to use
:py:meth:`.Repository.cherrypick()`. It is limited to cherry-picking with a
working copy and on-disk index.

.. code-block:: bash

    $ cd /path/to/repo
    $ git checkout basket
    $ git cherry-pick 9e044d03c

.. code-block:: python

    repo = pygit2.Repository('/path/to/repo')
    repo.checkout('basket')

    cherry_id = pygit2.Oid('9e044d03c')
    repo.cherrypick(cherry_id)

    if repo.index.conflicts is None:
        tree_id = repo.index.write_tree()

        cherry    = repo.get(cherry_id)
        committer = pygit2.Signature('Archimedes', 'archy@jpl-classics.org')

        repo.create_commit(basket.name, cherry.author, committer,
                           cherry.message, tree_id, [basket.target])
        del basket # outdated, prevent from accidentally using it

        repo.state_cleanup()


----------------------------------------------------------------------
Cherry-picking a commit without a working copy
----------------------------------------------------------------------

:py:meth:`~.Repository.cherrypick_commit` applies a commit to the tip of
`basket` and returns an in-memory index. It works on bare repositories
as well as repositories with a working copy. This only moves the branch,
so `basket` should not be the branch that is checked out. The example
raises an error on conflicts; alternatively, inspect `index.conflicts`,
resolve the conflicts in the index, and remove them with
``del index.conflicts[path]`` before writing the tree.

.. code-block:: python

    repo = pygit2.Repository('/path/to/repo')

    cherry = repo.revparse_single('9e044d03c').peel(pygit2.Commit)
    basket = repo.branches['basket']

    index = repo.cherrypick_commit(cherry, basket.peel(pygit2.Commit))
    if index.conflicts is not None:
        raise RuntimeError('cherry-pick produced conflicts')

    tree_id = index.write_tree(repo)
    committer = pygit2.Signature('Archimedes', 'archy@jpl-classics.org')

    repo.create_commit(basket.name, cherry.author, committer,
                       cherry.message, tree_id, [basket.target])
    del basket  # The branch reference is now outdated.

----------------------------------------------------------------------
References
----------------------------------------------------------------------

- git-cherry-pick_.

.. _git-cherry-pick: https://www.kernel.org/pub/software/scm/git/docs/git-cherry-pick.html
