**********************************************************************
Submodules
**********************************************************************

A submodule is a foreign repository that is embedded within a
dedicated subdirectory of the repositories tree.

.. autoclass:: pygit2.Repository
   :members: listall_submodules
   :noindex:

   .. py:attribute:: Repository.submodules

      The collection of submodules, an instance of
      :py:class:`pygit2.submodules.SubmoduleCollection`. Iterating over it
      yields :py:class:`pygit2.Submodule` objects. For example, to list the
      paths of the registered submodules::

         for submodule in repo.submodules:
             print(submodule.path)

.. autoclass:: pygit2.submodules.SubmoduleCollection
   :members:
   :special-members: __getitem__, __iter__


The Submodule type
====================

.. autoclass:: pygit2.Submodule
   :members:
