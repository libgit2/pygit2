# Copyright 2010-2026 The pygit2 contributors
#
# This file is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 2,
# as published by the Free Software Foundation.
#
# In addition to the permissions in the GNU General Public License,
# the authors give you unlimited permission to link the compiled
# version of this file into combinations with other programs,
# and to distribute those combinations without any restriction
# coming from the use of this file.  (The General Public License
# restrictions do apply in other respects; for example, they cover
# modification of the file, and distribution when not linked into
# a combined executable.)
#
# This file is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; see the file COPYING.  If not, write to
# the Free Software Foundation, 51 Franklin Street, Fifth Floor,
# Boston, MA 02110-1301, USA.

# ruff: noqa: F401 F403 F405

# Standard Library
import functools
import os
import typing
import warnings
from collections.abc import Callable

# High level API
from . import enums, utils
from ._build import __version__

# Low level API
from ._pygit2 import (
    GIT_FILTER_DRIVER_PRIORITY,
    GIT_OID_HEX_ZERO,
    GIT_OID_HEXSZ,
    GIT_OID_MINPREFIXLEN,
    GIT_OID_RAWSZ,
    GIT_STASH_APPLY_DEFAULT,
    GIT_STASH_APPLY_REINSTATE_INDEX,
    GIT_STASH_DEFAULT,
    GIT_STASH_INCLUDE_IGNORED,
    GIT_STASH_INCLUDE_UNTRACKED,
    GIT_STASH_KEEP_ALL,
    GIT_STASH_KEEP_INDEX,
    LIBGIT2_VER_MAJOR,
    LIBGIT2_VER_MINOR,
    LIBGIT2_VER_REVISION,
    LIBGIT2_VERSION,
    Blob,
    Branch,
    Commit,
    Diff,
    DiffDelta,
    DiffFile,
    DiffHunk,
    DiffLine,
    DiffStats,
    FilterSource,
    Mailmap,
    Note,
    Object,
    Odb,
    OdbBackend,
    OdbBackendLoose,
    OdbBackendPack,
    Oid,
    Patch,
    Refdb,
    RefdbBackend,
    RefdbFsBackend,
    Reference,
    RefLogEntry,
    RevSpec,
    Signature,
    Stash,
    Tag,
    Tree,
    TreeBuilder,
    Walker,
    Worktree,
    _cache_enums,
    discover_repository,
    filter_register,
    hash,
    hashfile,
    init_file_backend,
    reference_is_valid_name,
    tree_entry_cmp,
)
from .blame import Blame, BlameHunk
from .blob import BlobIO
from .callbacks import (
    CheckoutCallbacks,
    Payload,
    RemoteCallbacks,
    StashApplyCallbacks,
    get_credentials,
    git_clone_options,
    git_fetch_options,
    git_proxy_options,
)
from .config import (
    Config,
    DefaultConfig,
    RepositoryConfig,
)
from .credentials import *
from .errors import (
    AlreadyExistsError,
    AmbiguousError,
    AuthError,
    CertificateError,
    GitError,
    InvalidError,
    InvalidSpecError,
    NotFoundError,
    Passthrough,
    check_error,
)
from .ffi import C, ffi
from .filter import Filter
from .index import Index, IndexEntry
from .options import option
from .packbuilder import PackBuilder
from .rebase import Rebase, RebaseOperation
from .remotes import Remote
from .repository import Repository
from .settings import Settings
from .submodules import Submodule
from .transaction import ReferenceTransaction

# Features
features = enums.Feature(C.git_libgit2_features())

# libgit version tuple
LIBGIT2_VER = (LIBGIT2_VER_MAJOR, LIBGIT2_VER_MINOR, LIBGIT2_VER_REVISION)

# Let _pygit2 cache references to Python enum types.
# This is separate from PyInit__pygit2() to avoid a circular import.
_cache_enums()


def init_repository(
    path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | None,
    bare: bool = False,
    flags: enums.RepositoryInitFlag = enums.RepositoryInitFlag.MKPATH,
    mode: int | enums.RepositoryInitMode = enums.RepositoryInitMode.SHARED_UMASK,
    workdir_path: str | None = None,
    description: str | None = None,
    template_path: str | None = None,
    initial_head: str | None = None,
    origin_url: str | None = None,
) -> Repository:
    """
    Creates a new Git repository in the given *path*.

    If *bare* is True the repository will be bare, i.e. it will not have a
    working copy.

    The *flags* may be a combination of enums.RepositoryInitFlag constants:

    - BARE (overridden by the *bare* parameter)
    - NO_REINIT
    - NO_DOTGIT_DIR
    - MKDIR
    - MKPATH (set by default)
    - EXTERNAL_TEMPLATE

    The *mode* parameter may be any of the predefined modes in
    enums.RepositoryInitMode (SHARED_UMASK being the default), or a custom int.

    The *workdir_path*, *description*, *template_path*, *initial_head* and
    *origin_url* are all strings.

    If a repository already exists at *path*, it may be opened successfully but
    you must not rely on that behavior and should use the Repository
    constructor directly instead.

    See libgit2's documentation on git_repository_init_ext for further details.
    """
    # Pre-process input parameters
    if path is None:
        raise TypeError('Expected string type for path, found None.')

    if bare:
        flags |= enums.RepositoryInitFlag.BARE

    # Options
    options = ffi.new('git_repository_init_options *')
    C.git_repository_init_options_init(options, C.GIT_REPOSITORY_INIT_OPTIONS_VERSION)
    options.flags = int(flags)
    options.mode = mode

    if workdir_path:
        workdir_path_ref = ffi.new('char []', utils.encode_fs_path(workdir_path))
        options.workdir_path = workdir_path_ref

    if description:
        description_ref = ffi.new('char []', utils.encode_string(description))
        options.description = description_ref

    if template_path:
        template_path_ref = ffi.new('char []', utils.encode_fs_path(template_path))
        options.template_path = template_path_ref

    if initial_head:
        initial_head_ref = ffi.new('char []', utils.encode_string(initial_head))
        options.initial_head = initial_head_ref

    if origin_url:
        origin_url_ref = ffi.new('char []', utils.encode_string(origin_url))
        options.origin_url = origin_url_ref

    # Call
    crepository = ffi.new('git_repository **')
    err = C.git_repository_init_ext(crepository, utils.encode_fs_path(path), options)
    check_error(err)

    # Ok
    return Repository(utils.path_to_str(path))


def clone_repository(
    url: str | bytes | os.PathLike[str] | os.PathLike[bytes],
    path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
    bare: bool = False,
    repository: Callable | None = None,
    remote: Callable | None = None,
    checkout_branch: str | bytes | None = None,
    callbacks: RemoteCallbacks | None = None,
    depth: int = 0,
    proxy: None | bool | str = None,
) -> Repository:
    """
    Clones a new Git repository from *url* in the given *path*.

    Returns: a Repository class pointing to the newly cloned repository.

    Parameters:

    url : str or bytes or pathlike object
        URL of the repository to clone.
    path : str or bytes or pathlike object
        Local path to clone into.
    bare : bool
        Whether the local repository should be bare.
    remote : callable
        Callback for the remote to use.

        The remote callback has `(Repository, name, url) -> Remote` as a
        signature. The Remote it returns will be used instead of the default
        one.
    repository : callable
        Callback for the repository to use.

        The repository callback has `(path, bare) -> Repository` as a
        signature. The Repository it returns will be used instead of creating a
        new one.
    checkout_branch : str or bytes
        Branch to checkout after the clone. The default is to use the remote's
        default branch.
    callbacks : RemoteCallbacks
        Object which implements the callbacks as methods.

        The callbacks should be an object which inherits from
        `pyclass:RemoteCallbacks`.
    depth : int
        Number of commits to clone.

        If greater than 0, creates a shallow clone with a history truncated to
        the specified number of commits.
        The default is 0 (full commit history).
    proxy : None or True or str
        Proxy configuration. Can be one of:

        * `None` (the default) to disable proxy usage
        * `True` to enable automatic proxy detection
        * an url to a proxy (`http://proxy.example.org:3128/`)
    """

    if callbacks is None:
        callbacks = RemoteCallbacks()

    # Add repository and remote to the payload
    payload = callbacks
    payload.repository = repository
    payload.remote = remote

    with git_clone_options(payload):
        opts = payload.clone_options
        opts.bare = bare
        opts.fetch_opts.depth = depth

        if checkout_branch:
            checkout_branch_ref = ffi.new(
                'char []', utils.encode_string(checkout_branch)
            )
            opts.checkout_branch = checkout_branch_ref

        with git_fetch_options(payload, opts=opts.fetch_opts):
            with git_proxy_options(payload, opts.fetch_opts.proxy_opts, proxy):
                crepo = ffi.new('git_repository **')
                err = C.git_clone(
                    crepo, utils.encode_string(url), utils.encode_fs_path(path), opts
                )
                payload.check_error(err)

    # Ok
    return Repository._from_c(crepo[0], owned=True)


def filter_unregister(name: str) -> None:
    """
    Unregister the given filter.

    Note that the filter registry is not thread safe. Any registering or
    deregistering of filters should be done outside of any possible usage
    of the filters.

    In particular, any FilterLists that use the filter must have been garbage
    collected before you can unregister the filter.
    """
    from .filter import FilterList

    if FilterList._is_filter_in_use(name):
        raise RuntimeError(f"filter still in use: '{name}'")

    c_name = utils.encode_string(name)
    err = C.git_filter_unregister(c_name)
    check_error(err)


tree_entry_key = functools.cmp_to_key(tree_entry_cmp)

settings = Settings()

_DEPRECATED_GIT_CONSTANTS: dict[str, str] = {
    'GIT_APPLY_LOCATION_BOTH': 'ApplyLocation.BOTH',
    'GIT_APPLY_LOCATION_INDEX': 'ApplyLocation.INDEX',
    'GIT_APPLY_LOCATION_WORKDIR': 'ApplyLocation.WORKDIR',
    'GIT_BLAME_FIRST_PARENT': 'BlameFlag.FIRST_PARENT',
    'GIT_BLAME_IGNORE_WHITESPACE': 'BlameFlag.IGNORE_WHITESPACE',
    'GIT_BLAME_NORMAL': 'BlameFlag.NORMAL',
    'GIT_BLAME_TRACK_COPIES_ANY_COMMIT_COPIES': 'BlameFlag.TRACK_COPIES_ANY_COMMIT_COPIES',
    'GIT_BLAME_TRACK_COPIES_SAME_COMMIT_COPIES': 'BlameFlag.TRACK_COPIES_SAME_COMMIT_COPIES',
    'GIT_BLAME_TRACK_COPIES_SAME_COMMIT_MOVES': 'BlameFlag.TRACK_COPIES_SAME_COMMIT_MOVES',
    'GIT_BLAME_TRACK_COPIES_SAME_FILE': 'BlameFlag.TRACK_COPIES_SAME_FILE',
    'GIT_BLAME_USE_MAILMAP': 'BlameFlag.USE_MAILMAP',
    'GIT_BLOB_FILTER_ATTRIBUTES_FROM_COMMIT': 'BlobFilter.ATTRIBUTES_FROM_COMMIT',
    'GIT_BLOB_FILTER_ATTRIBUTES_FROM_HEAD': 'BlobFilter.ATTRIBUTES_FROM_HEAD',
    'GIT_BLOB_FILTER_CHECK_FOR_BINARY': 'BlobFilter.CHECK_FOR_BINARY',
    'GIT_BLOB_FILTER_NO_SYSTEM_ATTRIBUTES': 'BlobFilter.NO_SYSTEM_ATTRIBUTES',
    'GIT_BRANCH_ALL': 'BranchType.ALL',
    'GIT_BRANCH_LOCAL': 'BranchType.LOCAL',
    'GIT_BRANCH_REMOTE': 'BranchType.REMOTE',
    'GIT_CHECKOUT_ALLOW_CONFLICTS': 'CheckoutStrategy.ALLOW_CONFLICTS',
    'GIT_CHECKOUT_CONFLICT_STYLE_DIFF3': 'CheckoutStrategy.CONFLICT_STYLE_DIFF3',
    'GIT_CHECKOUT_CONFLICT_STYLE_MERGE': 'CheckoutStrategy.CONFLICT_STYLE_MERGE',
    'GIT_CHECKOUT_CONFLICT_STYLE_ZDIFF3': 'CheckoutStrategy.CONFLICT_STYLE_ZDIFF3',
    'GIT_CHECKOUT_DISABLE_PATHSPEC_MATCH': 'CheckoutStrategy.DISABLE_PATHSPEC_MATCH',
    'GIT_CHECKOUT_DONT_OVERWRITE_IGNORED': 'CheckoutStrategy.DONT_OVERWRITE_IGNORED',
    'GIT_CHECKOUT_DONT_REMOVE_EXISTING': 'CheckoutStrategy.DONT_REMOVE_EXISTING',
    'GIT_CHECKOUT_DONT_UPDATE_INDEX': 'CheckoutStrategy.DONT_UPDATE_INDEX',
    'GIT_CHECKOUT_DONT_WRITE_INDEX': 'CheckoutStrategy.DONT_WRITE_INDEX',
    'GIT_CHECKOUT_DRY_RUN': 'CheckoutStrategy.DRY_RUN',
    'GIT_CHECKOUT_FORCE': 'CheckoutStrategy.FORCE',
    'GIT_CHECKOUT_NONE': 'CheckoutStrategy.NONE',
    'GIT_CHECKOUT_NO_REFRESH': 'CheckoutStrategy.NO_REFRESH',
    'GIT_CHECKOUT_RECREATE_MISSING': 'CheckoutStrategy.RECREATE_MISSING',
    'GIT_CHECKOUT_REMOVE_IGNORED': 'CheckoutStrategy.REMOVE_IGNORED',
    'GIT_CHECKOUT_REMOVE_UNTRACKED': 'CheckoutStrategy.REMOVE_UNTRACKED',
    'GIT_CHECKOUT_SAFE': 'CheckoutStrategy.SAFE',
    'GIT_CHECKOUT_SKIP_LOCKED_DIRECTORIES': 'CheckoutStrategy.SKIP_LOCKED_DIRECTORIES',
    'GIT_CHECKOUT_SKIP_UNMERGED': 'CheckoutStrategy.SKIP_UNMERGED',
    'GIT_CHECKOUT_UPDATE_ONLY': 'CheckoutStrategy.UPDATE_ONLY',
    'GIT_CHECKOUT_USE_OURS': 'CheckoutStrategy.USE_OURS',
    'GIT_CHECKOUT_USE_THEIRS': 'CheckoutStrategy.USE_THEIRS',
    'GIT_CONFIG_HIGHEST_LEVEL': 'ConfigLevel.HIGHEST_LEVEL',
    'GIT_CONFIG_LEVEL_APP': 'ConfigLevel.APP',
    'GIT_CONFIG_LEVEL_GLOBAL': 'ConfigLevel.GLOBAL',
    'GIT_CONFIG_LEVEL_LOCAL': 'ConfigLevel.LOCAL',
    'GIT_CONFIG_LEVEL_PROGRAMDATA': 'ConfigLevel.PROGRAMDATA',
    'GIT_CONFIG_LEVEL_SYSTEM': 'ConfigLevel.SYSTEM',
    'GIT_CONFIG_LEVEL_WORKTREE': 'ConfigLevel.WORKTREE',
    'GIT_CONFIG_LEVEL_XDG': 'ConfigLevel.XDG',
    'GIT_DELTA_ADDED': 'DeltaStatus.ADDED',
    'GIT_DELTA_CONFLICTED': 'DeltaStatus.CONFLICTED',
    'GIT_DELTA_COPIED': 'DeltaStatus.COPIED',
    'GIT_DELTA_DELETED': 'DeltaStatus.DELETED',
    'GIT_DELTA_IGNORED': 'DeltaStatus.IGNORED',
    'GIT_DELTA_MODIFIED': 'DeltaStatus.MODIFIED',
    'GIT_DELTA_RENAMED': 'DeltaStatus.RENAMED',
    'GIT_DELTA_TYPECHANGE': 'DeltaStatus.TYPECHANGE',
    'GIT_DELTA_UNMODIFIED': 'DeltaStatus.UNMODIFIED',
    'GIT_DELTA_UNREADABLE': 'DeltaStatus.UNREADABLE',
    'GIT_DELTA_UNTRACKED': 'DeltaStatus.UNTRACKED',
    'GIT_DESCRIBE_ALL': 'DescribeStrategy.ALL',
    'GIT_DESCRIBE_DEFAULT': 'DescribeStrategy.DEFAULT',
    'GIT_DESCRIBE_TAGS': 'DescribeStrategy.TAGS',
    'GIT_DIFF_BREAK_REWRITES': 'DiffFind.BREAK_REWRITES',
    'GIT_DIFF_BREAK_REWRITES_FOR_RENAMES_ONLY': 'DiffFind.BREAK_REWRITES_FOR_RENAMES_ONLY',
    'GIT_DIFF_DISABLE_PATHSPEC_MATCH': 'DiffOption.DISABLE_PATHSPEC_MATCH',
    'GIT_DIFF_ENABLE_FAST_UNTRACKED_DIRS': 'DiffOption.ENABLE_FAST_UNTRACKED_DIRS',
    'GIT_DIFF_FIND_ALL': 'DiffFind.FIND_ALL',
    'GIT_DIFF_FIND_AND_BREAK_REWRITES': 'DiffFind.FIND_AND_BREAK_REWRITES',
    'GIT_DIFF_FIND_BY_CONFIG': 'DiffFind.FIND_BY_CONFIG',
    'GIT_DIFF_FIND_COPIES': 'DiffFind.FIND_COPIES',
    'GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED': 'DiffFind.FIND_COPIES_FROM_UNMODIFIED',
    'GIT_DIFF_FIND_DONT_IGNORE_WHITESPACE': 'DiffFind.FIND_DONT_IGNORE_WHITESPACE',
    'GIT_DIFF_FIND_EXACT_MATCH_ONLY': 'DiffFind.FIND_EXACT_MATCH_ONLY',
    'GIT_DIFF_FIND_FOR_UNTRACKED': 'DiffFind.FIND_FOR_UNTRACKED',
    'GIT_DIFF_FIND_IGNORE_LEADING_WHITESPACE': 'DiffFind.FIND_IGNORE_LEADING_WHITESPACE',
    'GIT_DIFF_FIND_IGNORE_WHITESPACE': 'DiffFind.FIND_IGNORE_WHITESPACE',
    'GIT_DIFF_FIND_REMOVE_UNMODIFIED': 'DiffFind.FIND_REMOVE_UNMODIFIED',
    'GIT_DIFF_FIND_RENAMES': 'DiffFind.FIND_RENAMES',
    'GIT_DIFF_FIND_RENAMES_FROM_REWRITES': 'DiffFind.FIND_RENAMES_FROM_REWRITES',
    'GIT_DIFF_FIND_REWRITES': 'DiffFind.FIND_REWRITES',
    'GIT_DIFF_FLAG_BINARY': 'DiffFlag.BINARY',
    'GIT_DIFF_FLAG_EXISTS': 'DiffFlag.EXISTS',
    'GIT_DIFF_FLAG_NOT_BINARY': 'DiffFlag.NOT_BINARY',
    'GIT_DIFF_FLAG_VALID_ID': 'DiffFlag.VALID_ID',
    'GIT_DIFF_FLAG_VALID_SIZE': 'DiffFlag.VALID_SIZE',
    'GIT_DIFF_FORCE_BINARY': 'DiffOption.FORCE_BINARY',
    'GIT_DIFF_FORCE_TEXT': 'DiffOption.FORCE_TEXT',
    'GIT_DIFF_IGNORE_BLANK_LINES': 'DiffOption.IGNORE_BLANK_LINES',
    'GIT_DIFF_IGNORE_CASE': 'DiffOption.IGNORE_CASE',
    'GIT_DIFF_IGNORE_FILEMODE': 'DiffOption.IGNORE_FILEMODE',
    'GIT_DIFF_IGNORE_SUBMODULES': 'DiffOption.IGNORE_SUBMODULES',
    'GIT_DIFF_IGNORE_WHITESPACE': 'DiffOption.IGNORE_WHITESPACE',
    'GIT_DIFF_IGNORE_WHITESPACE_CHANGE': 'DiffOption.IGNORE_WHITESPACE_CHANGE',
    'GIT_DIFF_IGNORE_WHITESPACE_EOL': 'DiffOption.IGNORE_WHITESPACE_EOL',
    'GIT_DIFF_INCLUDE_CASECHANGE': 'DiffOption.INCLUDE_CASECHANGE',
    'GIT_DIFF_INCLUDE_IGNORED': 'DiffOption.INCLUDE_IGNORED',
    'GIT_DIFF_INCLUDE_TYPECHANGE': 'DiffOption.INCLUDE_TYPECHANGE',
    'GIT_DIFF_INCLUDE_TYPECHANGE_TREES': 'DiffOption.INCLUDE_TYPECHANGE_TREES',
    'GIT_DIFF_INCLUDE_UNMODIFIED': 'DiffOption.INCLUDE_UNMODIFIED',
    'GIT_DIFF_INCLUDE_UNREADABLE': 'DiffOption.INCLUDE_UNREADABLE',
    'GIT_DIFF_INCLUDE_UNREADABLE_AS_UNTRACKED': 'DiffOption.INCLUDE_UNREADABLE_AS_UNTRACKED',
    'GIT_DIFF_INCLUDE_UNTRACKED': 'DiffOption.INCLUDE_UNTRACKED',
    'GIT_DIFF_INDENT_HEURISTIC': 'DiffOption.INDENT_HEURISTIC',
    'GIT_DIFF_MINIMAL': 'DiffOption.MINIMAL',
    'GIT_DIFF_NORMAL': 'DiffOption.NORMAL',
    'GIT_DIFF_PATIENCE': 'DiffOption.PATIENCE',
    'GIT_DIFF_RECURSE_IGNORED_DIRS': 'DiffOption.RECURSE_IGNORED_DIRS',
    'GIT_DIFF_RECURSE_UNTRACKED_DIRS': 'DiffOption.RECURSE_UNTRACKED_DIRS',
    'GIT_DIFF_REVERSE': 'DiffOption.REVERSE',
    'GIT_DIFF_SHOW_BINARY': 'DiffOption.SHOW_BINARY',
    'GIT_DIFF_SHOW_UNMODIFIED': 'DiffOption.SHOW_UNMODIFIED',
    'GIT_DIFF_SHOW_UNTRACKED_CONTENT': 'DiffOption.SHOW_UNTRACKED_CONTENT',
    'GIT_DIFF_SKIP_BINARY_CHECK': 'DiffOption.SKIP_BINARY_CHECK',
    'GIT_DIFF_STATS_FULL': 'DiffStatsFormat.FULL',
    'GIT_DIFF_STATS_INCLUDE_SUMMARY': 'DiffStatsFormat.INCLUDE_SUMMARY',
    'GIT_DIFF_STATS_NONE': 'DiffStatsFormat.NONE',
    'GIT_DIFF_STATS_NUMBER': 'DiffStatsFormat.NUMBER',
    'GIT_DIFF_STATS_SHORT': 'DiffStatsFormat.SHORT',
    'GIT_DIFF_UPDATE_INDEX': 'DiffOption.UPDATE_INDEX',
    'GIT_FILEMODE_BLOB': 'FileMode.BLOB',
    'GIT_FILEMODE_BLOB_EXECUTABLE': 'FileMode.BLOB_EXECUTABLE',
    'GIT_FILEMODE_COMMIT': 'FileMode.COMMIT',
    'GIT_FILEMODE_LINK': 'FileMode.LINK',
    'GIT_FILEMODE_TREE': 'FileMode.TREE',
    'GIT_FILEMODE_UNREADABLE': 'FileMode.UNREADABLE',
    'GIT_FILTER_ALLOW_UNSAFE': 'FilterFlag.ALLOW_UNSAFE',
    'GIT_FILTER_ATTRIBUTES_FROM_COMMIT': 'FilterFlag.ATTRIBUTES_FROM_COMMIT',
    'GIT_FILTER_ATTRIBUTES_FROM_HEAD': 'FilterFlag.ATTRIBUTES_FROM_HEAD',
    'GIT_FILTER_CLEAN': 'FilterMode.CLEAN',
    'GIT_FILTER_DEFAULT': 'FilterFlag.DEFAULT',
    'GIT_FILTER_NO_SYSTEM_ATTRIBUTES': 'FilterFlag.NO_SYSTEM_ATTRIBUTES',
    'GIT_FILTER_SMUDGE': 'FilterMode.SMUDGE',
    'GIT_FILTER_TO_ODB': 'FilterMode.TO_ODB',
    'GIT_FILTER_TO_WORKTREE': 'FilterMode.TO_WORKTREE',
    'GIT_MERGE_ANALYSIS_FASTFORWARD': 'MergeAnalysis.FASTFORWARD',
    'GIT_MERGE_ANALYSIS_NONE': 'MergeAnalysis.NONE',
    'GIT_MERGE_ANALYSIS_NORMAL': 'MergeAnalysis.NORMAL',
    'GIT_MERGE_ANALYSIS_UNBORN': 'MergeAnalysis.UNBORN',
    'GIT_MERGE_ANALYSIS_UP_TO_DATE': 'MergeAnalysis.UP_TO_DATE',
    'GIT_MERGE_PREFERENCE_FASTFORWARD_ONLY': 'MergePreference.FASTFORWARD_ONLY',
    'GIT_MERGE_PREFERENCE_NONE': 'MergePreference.NONE',
    'GIT_MERGE_PREFERENCE_NO_FASTFORWARD': 'MergePreference.NO_FASTFORWARD',
    'GIT_OBJECT_ANY': 'ObjectType.ANY',
    'GIT_OBJECT_BLOB': 'ObjectType.BLOB',
    'GIT_OBJECT_COMMIT': 'ObjectType.COMMIT',
    'GIT_OBJECT_INVALID': 'ObjectType.INVALID',
    'GIT_OBJECT_OFS_DELTA': 'ObjectType.OFS_DELTA',
    'GIT_OBJECT_REF_DELTA': 'ObjectType.REF_DELTA',
    'GIT_OBJECT_TAG': 'ObjectType.TAG',
    'GIT_OBJECT_TREE': 'ObjectType.TREE',
    'GIT_REFERENCES_ALL': 'ReferenceFilter.ALL',
    'GIT_REFERENCES_BRANCHES': 'ReferenceFilter.BRANCHES',
    'GIT_REFERENCES_TAGS': 'ReferenceFilter.TAGS',
    'GIT_RESET_HARD': 'ResetMode.HARD',
    'GIT_RESET_MIXED': 'ResetMode.MIXED',
    'GIT_RESET_SOFT': 'ResetMode.SOFT',
    'GIT_REVSPEC_MERGE_BASE': 'RevSpecFlag.MERGE_BASE',
    'GIT_REVSPEC_RANGE': 'RevSpecFlag.RANGE',
    'GIT_REVSPEC_SINGLE': 'RevSpecFlag.SINGLE',
    'GIT_SORT_NONE': 'SortMode.NONE',
    'GIT_SORT_REVERSE': 'SortMode.REVERSE',
    'GIT_SORT_TIME': 'SortMode.TIME',
    'GIT_SORT_TOPOLOGICAL': 'SortMode.TOPOLOGICAL',
    'GIT_STATUS_CONFLICTED': 'FileStatus.CONFLICTED',
    'GIT_STATUS_CURRENT': 'FileStatus.CURRENT',
    'GIT_STATUS_IGNORED': 'FileStatus.IGNORED',
    'GIT_STATUS_INDEX_DELETED': 'FileStatus.INDEX_DELETED',
    'GIT_STATUS_INDEX_MODIFIED': 'FileStatus.INDEX_MODIFIED',
    'GIT_STATUS_INDEX_NEW': 'FileStatus.INDEX_NEW',
    'GIT_STATUS_INDEX_RENAMED': 'FileStatus.INDEX_RENAMED',
    'GIT_STATUS_INDEX_TYPECHANGE': 'FileStatus.INDEX_TYPECHANGE',
    'GIT_STATUS_WT_DELETED': 'FileStatus.WT_DELETED',
    'GIT_STATUS_WT_MODIFIED': 'FileStatus.WT_MODIFIED',
    'GIT_STATUS_WT_NEW': 'FileStatus.WT_NEW',
    'GIT_STATUS_WT_RENAMED': 'FileStatus.WT_RENAMED',
    'GIT_STATUS_WT_TYPECHANGE': 'FileStatus.WT_TYPECHANGE',
    'GIT_STATUS_WT_UNREADABLE': 'FileStatus.WT_UNREADABLE',
    'GIT_SUBMODULE_IGNORE_ALL': 'SubmoduleIgnore.ALL',
    'GIT_SUBMODULE_IGNORE_DIRTY': 'SubmoduleIgnore.DIRTY',
    'GIT_SUBMODULE_IGNORE_NONE': 'SubmoduleIgnore.NONE',
    'GIT_SUBMODULE_IGNORE_UNSPECIFIED': 'SubmoduleIgnore.UNSPECIFIED',
    'GIT_SUBMODULE_IGNORE_UNTRACKED': 'SubmoduleIgnore.UNTRACKED',
    'GIT_SUBMODULE_STATUS_INDEX_ADDED': 'SubmoduleStatus.INDEX_ADDED',
    'GIT_SUBMODULE_STATUS_INDEX_DELETED': 'SubmoduleStatus.INDEX_DELETED',
    'GIT_SUBMODULE_STATUS_INDEX_MODIFIED': 'SubmoduleStatus.INDEX_MODIFIED',
    'GIT_SUBMODULE_STATUS_IN_CONFIG': 'SubmoduleStatus.IN_CONFIG',
    'GIT_SUBMODULE_STATUS_IN_HEAD': 'SubmoduleStatus.IN_HEAD',
    'GIT_SUBMODULE_STATUS_IN_INDEX': 'SubmoduleStatus.IN_INDEX',
    'GIT_SUBMODULE_STATUS_IN_WD': 'SubmoduleStatus.IN_WD',
    'GIT_SUBMODULE_STATUS_WD_ADDED': 'SubmoduleStatus.WD_ADDED',
    'GIT_SUBMODULE_STATUS_WD_DELETED': 'SubmoduleStatus.WD_DELETED',
    'GIT_SUBMODULE_STATUS_WD_INDEX_MODIFIED': 'SubmoduleStatus.WD_INDEX_MODIFIED',
    'GIT_SUBMODULE_STATUS_WD_MODIFIED': 'SubmoduleStatus.WD_MODIFIED',
    'GIT_SUBMODULE_STATUS_WD_UNINITIALIZED': 'SubmoduleStatus.WD_UNINITIALIZED',
    'GIT_SUBMODULE_STATUS_WD_UNTRACKED': 'SubmoduleStatus.WD_UNTRACKED',
    'GIT_SUBMODULE_STATUS_WD_WD_MODIFIED': 'SubmoduleStatus.WD_WD_MODIFIED',
}


def __getattr__(name: str) -> typing.Any:
    if name in _DEPRECATED_GIT_CONSTANTS:
        replacement = _DEPRECATED_GIT_CONSTANTS[name]
        warnings.warn(
            f'pygit2.{name} is deprecated, use pygit2.enums.{replacement} instead',
            DeprecationWarning,
            stacklevel=2,
        )
        enum_name, member_name = replacement.split('.')
        return getattr(getattr(enums, enum_name), member_name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


__all__ = (
    # Standard Library
    'functools',
    'os',
    'typing',
    # Standard Library symbols
    'TYPE_CHECKING',
    'annotations',
    # Low level API
    'GIT_OID_HEX_ZERO',
    'GIT_OID_HEXSZ',
    'GIT_OID_MINPREFIXLEN',
    'GIT_OID_RAWSZ',
    'LIBGIT2_VER_MAJOR',
    'LIBGIT2_VER_MINOR',
    'LIBGIT2_VER_REVISION',
    'LIBGIT2_VERSION',
    'Object',
    'Reference',
    'AlreadyExistsError',
    'AmbiguousError',
    'AuthError',
    'Blob',
    'Branch',
    'CertificateError',
    'Commit',
    'DefaultConfig',
    'Diff',
    'DiffDelta',
    'DiffFile',
    'DiffHunk',
    'DiffLine',
    'DiffStats',
    'GitError',
    'InvalidError',
    'InvalidSpecError',
    'Mailmap',
    'Note',
    'NotFoundError',
    'Odb',
    'OdbBackend',
    'OdbBackendLoose',
    'OdbBackendPack',
    'Oid',
    'Patch',
    'RefLogEntry',
    'Refdb',
    'RefdbBackend',
    'RefdbFsBackend',
    'RevSpec',
    'Signature',
    'Stash',
    'Tag',
    'Tree',
    'TreeBuilder',
    'Walker',
    'Worktree',
    'discover_repository',
    'hash',
    'hashfile',
    'init_file_backend',
    'option',
    'reference_is_valid_name',
    'tree_entry_cmp',
    # Low Level API (not present in .pyi)
    'FilterSource',
    'filter_register',
    'GIT_APPLY_LOCATION_BOTH',
    'GIT_APPLY_LOCATION_INDEX',
    'GIT_APPLY_LOCATION_WORKDIR',
    'GIT_BLAME_FIRST_PARENT',
    'GIT_BLAME_IGNORE_WHITESPACE',
    'GIT_BLAME_NORMAL',
    'GIT_BLAME_TRACK_COPIES_ANY_COMMIT_COPIES',
    'GIT_BLAME_TRACK_COPIES_SAME_COMMIT_COPIES',
    'GIT_BLAME_TRACK_COPIES_SAME_COMMIT_MOVES',
    'GIT_BLAME_TRACK_COPIES_SAME_FILE',
    'GIT_BLAME_USE_MAILMAP',
    'GIT_BLOB_FILTER_ATTRIBUTES_FROM_COMMIT',
    'GIT_BLOB_FILTER_ATTRIBUTES_FROM_HEAD',
    'GIT_BLOB_FILTER_CHECK_FOR_BINARY',
    'GIT_BLOB_FILTER_NO_SYSTEM_ATTRIBUTES',
    'GIT_BRANCH_ALL',
    'GIT_BRANCH_LOCAL',
    'GIT_BRANCH_REMOTE',
    'GIT_CHECKOUT_ALLOW_CONFLICTS',
    'GIT_CHECKOUT_CONFLICT_STYLE_DIFF3',
    'GIT_CHECKOUT_CONFLICT_STYLE_MERGE',
    'GIT_CHECKOUT_CONFLICT_STYLE_ZDIFF3',
    'GIT_CHECKOUT_DISABLE_PATHSPEC_MATCH',
    'GIT_CHECKOUT_DONT_OVERWRITE_IGNORED',
    'GIT_CHECKOUT_DONT_REMOVE_EXISTING',
    'GIT_CHECKOUT_DONT_UPDATE_INDEX',
    'GIT_CHECKOUT_DONT_WRITE_INDEX',
    'GIT_CHECKOUT_DRY_RUN',
    'GIT_CHECKOUT_FORCE',
    'GIT_CHECKOUT_NO_REFRESH',
    'GIT_CHECKOUT_NONE',
    'GIT_CHECKOUT_RECREATE_MISSING',
    'GIT_CHECKOUT_REMOVE_IGNORED',
    'GIT_CHECKOUT_REMOVE_UNTRACKED',
    'GIT_CHECKOUT_SAFE',
    'GIT_CHECKOUT_SKIP_LOCKED_DIRECTORIES',
    'GIT_CHECKOUT_SKIP_UNMERGED',
    'GIT_CHECKOUT_UPDATE_ONLY',
    'GIT_CHECKOUT_USE_OURS',
    'GIT_CHECKOUT_USE_THEIRS',
    'GIT_CONFIG_HIGHEST_LEVEL',
    'GIT_CONFIG_LEVEL_APP',
    'GIT_CONFIG_LEVEL_GLOBAL',
    'GIT_CONFIG_LEVEL_LOCAL',
    'GIT_CONFIG_LEVEL_PROGRAMDATA',
    'GIT_CONFIG_LEVEL_SYSTEM',
    'GIT_CONFIG_LEVEL_WORKTREE',
    'GIT_CONFIG_LEVEL_XDG',
    'GIT_DELTA_ADDED',
    'GIT_DELTA_CONFLICTED',
    'GIT_DELTA_COPIED',
    'GIT_DELTA_DELETED',
    'GIT_DELTA_IGNORED',
    'GIT_DELTA_MODIFIED',
    'GIT_DELTA_RENAMED',
    'GIT_DELTA_TYPECHANGE',
    'GIT_DELTA_UNMODIFIED',
    'GIT_DELTA_UNREADABLE',
    'GIT_DELTA_UNTRACKED',
    'GIT_DESCRIBE_ALL',
    'GIT_DESCRIBE_DEFAULT',
    'GIT_DESCRIBE_TAGS',
    'GIT_DIFF_BREAK_REWRITES_FOR_RENAMES_ONLY',
    'GIT_DIFF_BREAK_REWRITES',
    'GIT_DIFF_DISABLE_PATHSPEC_MATCH',
    'GIT_DIFF_ENABLE_FAST_UNTRACKED_DIRS',
    'GIT_DIFF_FIND_ALL',
    'GIT_DIFF_FIND_AND_BREAK_REWRITES',
    'GIT_DIFF_FIND_BY_CONFIG',
    'GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED',
    'GIT_DIFF_FIND_COPIES',
    'GIT_DIFF_FIND_DONT_IGNORE_WHITESPACE',
    'GIT_DIFF_FIND_EXACT_MATCH_ONLY',
    'GIT_DIFF_FIND_FOR_UNTRACKED',
    'GIT_DIFF_FIND_IGNORE_LEADING_WHITESPACE',
    'GIT_DIFF_FIND_IGNORE_WHITESPACE',
    'GIT_DIFF_FIND_REMOVE_UNMODIFIED',
    'GIT_DIFF_FIND_RENAMES_FROM_REWRITES',
    'GIT_DIFF_FIND_RENAMES',
    'GIT_DIFF_FIND_REWRITES',
    'GIT_DIFF_FLAG_BINARY',
    'GIT_DIFF_FLAG_EXISTS',
    'GIT_DIFF_FLAG_NOT_BINARY',
    'GIT_DIFF_FLAG_VALID_ID',
    'GIT_DIFF_FLAG_VALID_SIZE',
    'GIT_DIFF_FORCE_BINARY',
    'GIT_DIFF_FORCE_TEXT',
    'GIT_DIFF_IGNORE_BLANK_LINES',
    'GIT_DIFF_IGNORE_CASE',
    'GIT_DIFF_IGNORE_FILEMODE',
    'GIT_DIFF_IGNORE_SUBMODULES',
    'GIT_DIFF_IGNORE_WHITESPACE_CHANGE',
    'GIT_DIFF_IGNORE_WHITESPACE_EOL',
    'GIT_DIFF_IGNORE_WHITESPACE',
    'GIT_DIFF_INCLUDE_CASECHANGE',
    'GIT_DIFF_INCLUDE_IGNORED',
    'GIT_DIFF_INCLUDE_TYPECHANGE_TREES',
    'GIT_DIFF_INCLUDE_TYPECHANGE',
    'GIT_DIFF_INCLUDE_UNMODIFIED',
    'GIT_DIFF_INCLUDE_UNREADABLE_AS_UNTRACKED',
    'GIT_DIFF_INCLUDE_UNREADABLE',
    'GIT_DIFF_INCLUDE_UNTRACKED',
    'GIT_DIFF_INDENT_HEURISTIC',
    'GIT_DIFF_MINIMAL',
    'GIT_DIFF_NORMAL',
    'GIT_DIFF_PATIENCE',
    'GIT_DIFF_RECURSE_IGNORED_DIRS',
    'GIT_DIFF_RECURSE_UNTRACKED_DIRS',
    'GIT_DIFF_REVERSE',
    'GIT_DIFF_SHOW_BINARY',
    'GIT_DIFF_SHOW_UNMODIFIED',
    'GIT_DIFF_SHOW_UNTRACKED_CONTENT',
    'GIT_DIFF_SKIP_BINARY_CHECK',
    'GIT_DIFF_STATS_FULL',
    'GIT_DIFF_STATS_INCLUDE_SUMMARY',
    'GIT_DIFF_STATS_NONE',
    'GIT_DIFF_STATS_NUMBER',
    'GIT_DIFF_STATS_SHORT',
    'GIT_DIFF_UPDATE_INDEX',
    'GIT_FILEMODE_BLOB_EXECUTABLE',
    'GIT_FILEMODE_BLOB',
    'GIT_FILEMODE_COMMIT',
    'GIT_FILEMODE_LINK',
    'GIT_FILEMODE_TREE',
    'GIT_FILEMODE_UNREADABLE',
    'GIT_FILTER_ALLOW_UNSAFE',
    'GIT_FILTER_ATTRIBUTES_FROM_COMMIT',
    'GIT_FILTER_ATTRIBUTES_FROM_HEAD',
    'GIT_FILTER_CLEAN',
    'GIT_FILTER_DEFAULT',
    'GIT_FILTER_DRIVER_PRIORITY',
    'GIT_FILTER_NO_SYSTEM_ATTRIBUTES',
    'GIT_FILTER_SMUDGE',
    'GIT_FILTER_TO_ODB',
    'GIT_FILTER_TO_WORKTREE',
    'GIT_MERGE_ANALYSIS_FASTFORWARD',
    'GIT_MERGE_ANALYSIS_NONE',
    'GIT_MERGE_ANALYSIS_NORMAL',
    'GIT_MERGE_ANALYSIS_UNBORN',
    'GIT_MERGE_ANALYSIS_UP_TO_DATE',
    'GIT_MERGE_PREFERENCE_FASTFORWARD_ONLY',
    'GIT_MERGE_PREFERENCE_NO_FASTFORWARD',
    'GIT_MERGE_PREFERENCE_NONE',
    'GIT_OBJECT_ANY',
    'GIT_OBJECT_BLOB',
    'GIT_OBJECT_COMMIT',
    'GIT_OBJECT_INVALID',
    'GIT_OBJECT_OFS_DELTA',
    'GIT_OBJECT_REF_DELTA',
    'GIT_OBJECT_TAG',
    'GIT_OBJECT_TREE',
    'GIT_REFERENCES_ALL',
    'GIT_REFERENCES_BRANCHES',
    'GIT_REFERENCES_TAGS',
    'GIT_RESET_HARD',
    'GIT_RESET_MIXED',
    'GIT_RESET_SOFT',
    'GIT_REVSPEC_MERGE_BASE',
    'GIT_REVSPEC_RANGE',
    'GIT_REVSPEC_SINGLE',
    'GIT_SORT_NONE',
    'GIT_SORT_REVERSE',
    'GIT_SORT_TIME',
    'GIT_SORT_TOPOLOGICAL',
    'GIT_STASH_APPLY_DEFAULT',
    'GIT_STASH_APPLY_REINSTATE_INDEX',
    'GIT_STASH_DEFAULT',
    'GIT_STASH_INCLUDE_IGNORED',
    'GIT_STASH_INCLUDE_UNTRACKED',
    'GIT_STASH_KEEP_ALL',
    'GIT_STASH_KEEP_INDEX',
    'GIT_STATUS_CONFLICTED',
    'GIT_STATUS_CURRENT',
    'GIT_STATUS_IGNORED',
    'GIT_STATUS_INDEX_DELETED',
    'GIT_STATUS_INDEX_MODIFIED',
    'GIT_STATUS_INDEX_NEW',
    'GIT_STATUS_INDEX_RENAMED',
    'GIT_STATUS_INDEX_TYPECHANGE',
    'GIT_STATUS_WT_DELETED',
    'GIT_STATUS_WT_MODIFIED',
    'GIT_STATUS_WT_NEW',
    'GIT_STATUS_WT_RENAMED',
    'GIT_STATUS_WT_TYPECHANGE',
    'GIT_STATUS_WT_UNREADABLE',
    'GIT_SUBMODULE_IGNORE_ALL',
    'GIT_SUBMODULE_IGNORE_DIRTY',
    'GIT_SUBMODULE_IGNORE_NONE',
    'GIT_SUBMODULE_IGNORE_UNSPECIFIED',
    'GIT_SUBMODULE_IGNORE_UNTRACKED',
    'GIT_SUBMODULE_STATUS_IN_CONFIG',
    'GIT_SUBMODULE_STATUS_IN_HEAD',
    'GIT_SUBMODULE_STATUS_IN_INDEX',
    'GIT_SUBMODULE_STATUS_IN_WD',
    'GIT_SUBMODULE_STATUS_INDEX_ADDED',
    'GIT_SUBMODULE_STATUS_INDEX_DELETED',
    'GIT_SUBMODULE_STATUS_INDEX_MODIFIED',
    'GIT_SUBMODULE_STATUS_WD_ADDED',
    'GIT_SUBMODULE_STATUS_WD_DELETED',
    'GIT_SUBMODULE_STATUS_WD_INDEX_MODIFIED',
    'GIT_SUBMODULE_STATUS_WD_MODIFIED',
    'GIT_SUBMODULE_STATUS_WD_UNINITIALIZED',
    'GIT_SUBMODULE_STATUS_WD_UNTRACKED',
    'GIT_SUBMODULE_STATUS_WD_WD_MODIFIED',
    # High level API.
    'enums',
    'blame',
    'Blame',
    'BlameHunk',
    'blob',
    'BlobIO',
    'callbacks',
    'Payload',
    'RemoteCallbacks',
    'CheckoutCallbacks',
    'StashApplyCallbacks',
    'git_clone_options',
    'git_fetch_options',
    'git_proxy_options',
    'get_credentials',
    'config',
    'Config',
    'credentials',
    'CredentialType',
    'Username',
    'UserPass',
    'Keypair',
    'KeypairFromAgent',
    'KeypairFromMemory',
    'errors',
    'check_error',
    'Passthrough',
    'ffi',
    'C',
    'filter',
    'Filter',
    'index',
    'Index',
    'IndexEntry',
    'packbuilder',
    'PackBuilder',
    'rebase',
    'Rebase',
    'RebaseOperation',
    'refspec',
    'remotes',
    'Remote',
    'repository',
    'Repository',
    'RepositoryConfig',
    'branches',
    'references',
    'settings',
    'Settings',
    'submodules',
    'Submodule',
    'transaction',
    'ReferenceTransaction',
    'utils',
    # __init__ module defined symbols
    'features',
    'LIBGIT2_VER',
    'init_repository',
    'clone_repository',
    'tree_entry_key',
)
