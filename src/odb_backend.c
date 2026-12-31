/*
 * Copyright 2010-2026 The pygit2 contributors
 *
 * This file is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License, version 2,
 * as published by the Free Software Foundation.
 *
 * In addition to the permissions in the GNU General Public License,
 * the authors give you unlimited permission to link the compiled
 * version of this file into combinations with other programs,
 * and to distribute those combinations without any restriction
 * coming from the use of this file.  (The General Public License
 * restrictions do apply in other respects; for example, they cover
 * modification of the file, and distribution when not linked into
 * a combined executable.)
 *
 * This file is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program; see the file COPYING.  If not, write to
 * the Free Software Foundation, 51 Franklin Street, Fifth Floor,
 * Boston, MA 02110-1301, USA.
 *
 *
 * TODO This still needs much work to make it usable, and maintanable!
 * - Create OdbBackendCustomType that inherits from OdbBackendType.
 *   OdbBackendType should not be subclassed, instead subclass
 *   OdbBackendCustomType to develop custom backends in Python.
 *   Implement this new type in src/odb_backend_custom.c
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "error.h"
#include "object.h"
#include "odb_backend.h"
#include "oid.h"
#include "types.h"
#include "utils.h"
#include <git2/odb_backend.h>
#include <git2/sys/alloc.h>
#include <git2/sys/odb_backend.h>

/*
 * The callbacks below may be called by libgit2 without the GIL: cffi releases
 * it around every C call, and functions such as git_index_add_bypath end up
 * here. So they must acquire it before calling into Python.
 */

static int
pgit_odb_backend_read(void **ptr, size_t *sz, git_object_t *type,
                      git_odb_backend *_be, const git_oid *oid)
{
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    PyObject *result = NULL;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();

    PyObject *py_oid = git_oid_to_python(oid);
    if (py_oid == NULL)
        goto done;

    result = PyObject_CallMethod(be->py_backend, "read_cb", "N", py_oid);
    if (result == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    const char *bytes;
    Py_ssize_t type_value;
    Py_ssize_t py_sz;
    if (!PyArg_ParseTuple(result, "ny#", &type_value, &bytes, &py_sz) || !bytes)
        goto done;
    *type = (git_object_t)type_value;
    *sz = (size_t)py_sz;

    *ptr = git_odb_backend_data_alloc(_be, *sz);
    if (!*ptr)
        goto done;

    memcpy(*ptr, bytes, *sz);
    err = 0;

done:
    Py_XDECREF(result);
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_read_prefix(git_oid *oid_out, void **ptr, size_t *sz, git_object_t *type,
                             git_odb_backend *_be, const git_oid *short_id, size_t len)
{
    // short_id to hex
    char short_id_hex[GIT_OID_SHA1_HEXSIZE];
    git_oid_nfmt(short_id_hex, len, short_id);

    // Call callback
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();
    PyObject *result = PyObject_CallMethod(be->py_backend, "read_prefix_cb", "s#", short_id_hex, len);
    if (result == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    // Parse output from callback
    PyObject *py_oid_out;
    Py_ssize_t type_value;
    Py_ssize_t py_sz;
    const char *bytes;
    if (!PyArg_ParseTuple(result, "ny#O", &type_value, &bytes, &py_sz, &py_oid_out) || !bytes)
        goto done;
    *type = (git_object_t)type_value;
    *sz = (size_t)py_sz;

    *ptr = git_odb_backend_data_alloc(_be, *sz);
    if (!*ptr)
        goto done;

    memcpy(*ptr, bytes, *sz);
    if (py_oid_to_git_oid(py_oid_out, oid_out) == 0)
        goto done;
    err = 0;

done:
    Py_XDECREF(result);
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_read_header(size_t *len, git_object_t *type,
                             git_odb_backend *_be, const git_oid *oid)
{
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    PyObject *result = NULL;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();

    PyObject *py_oid = git_oid_to_python(oid);
    if (py_oid == NULL)
        goto done;

    result = PyObject_CallMethod(be->py_backend, "read_header_cb", "N", py_oid);
    if (result == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    Py_ssize_t type_value;
    if (!PyArg_ParseTuple(result, "nn", &type_value, len))
        goto done;
    *type = (git_object_t)type_value;
    err = 0;

done:
    Py_XDECREF(result);
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_write(git_odb_backend *_be, const git_oid *oid,
        const void *data, size_t sz, git_object_t typ)
{
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    PyObject *result = NULL;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();

    PyObject *py_oid = git_oid_to_python(oid);
    if (py_oid == NULL)
        goto done;

    result = PyObject_CallMethod(be->py_backend, "write_cb", "Ny#i", py_oid, data, sz, (int)typ);
    if (result == NULL) {
        err = git_error_for_exc();
        goto done;
    }
    err = 0;

done:
    Py_XDECREF(result);
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_exists(git_odb_backend *_be, const git_oid *oid)
{
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    PyObject *result = NULL;
    int r = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();

    PyObject *py_oid = git_oid_to_python(oid);
    if (py_oid == NULL)
        goto done;

    result = PyObject_CallMethod(be->py_backend, "exists_cb", "N", py_oid);
    if (result == NULL) {
        r = git_error_for_exc();
        goto done;
    }

    r = PyObject_IsTrue(result);

done:
    Py_XDECREF(result);
    PyGILState_Release(gil);
    return r;
}

static int
pgit_odb_backend_exists_prefix(git_oid *out, git_odb_backend *_be,
                               const git_oid *short_id, size_t len)
{
    // short_id to hex
    char short_id_hex[GIT_OID_SHA1_HEXSIZE];
    git_oid_nfmt(short_id_hex, len, short_id);

    // Call callback
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();
    PyObject *py_oid = PyObject_CallMethod(be->py_backend, "exists_prefix_cb", "s#", short_id_hex, len);
    if (py_oid == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    if (py_oid_to_git_oid(py_oid, out) == 0)
        goto done;
    err = 0;

done:
    Py_XDECREF(py_oid);
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_refresh(git_odb_backend *_be)
{
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    PyGILState_STATE gil = PyGILState_Ensure();
    PyObject_CallMethod(be->py_backend, "refresh_cb", NULL);
    int err = git_error_for_exc();
    PyGILState_Release(gil);
    return err;
}

static int
pgit_odb_backend_foreach(git_odb_backend *_be,
        git_odb_foreach_cb cb, void *payload)
{
    PyObject *item;
    PyObject *iterator = NULL;
    git_oid oid;
    pgit_odb_backend *be = (pgit_odb_backend *)_be;
    int err = GIT_EUSER;
    PyGILState_STATE gil = PyGILState_Ensure();

    /* Call the Python __iter__ method directly. PyObject_GetIter would invoke
     * the C tp_iter slot (OdbBackend_as_iter), which calls this function back
     * and causes infinite recursion for Python backends. */
    PyObject *iter_method = PyObject_GetAttrString((PyObject *)be->py_backend, "__iter__");
    if (iter_method == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    iterator = PyObject_CallObject(iter_method, NULL);
    Py_DECREF(iter_method);
    if (iterator == NULL) {
        err = git_error_for_exc();
        goto done;
    }

    while ((item = PyIter_Next(iterator))) {
        size_t len = py_oid_to_git_oid(item, &oid);
        Py_DECREF(item);
        if (len == 0)
            goto done;
        if (cb(&oid, payload) != 0)
            goto done;
    }

    err = git_error_for_exc();

done:
    Py_XDECREF(iterator);
    PyGILState_Release(gil);
    return err;
}

static void
pgit_odb_backend_free(git_odb_backend *backend)
{
    pgit_odb_backend *custom_backend = (pgit_odb_backend *)backend;
    PyGILState_STATE gil = PyGILState_Ensure();
    Py_DECREF(custom_backend->py_backend);
    PyGILState_Release(gil);
}

int
OdbBackend_init(OdbBackend *self, PyObject *args, PyObject *kwds)
{
    // Check input arguments
    if (args && PyTuple_Size(args) > 0) {
        PyErr_SetString(PyExc_TypeError, "OdbBackend takes no arguments");
        return -1;
    }

    if (kwds && PyDict_Size(kwds) > 0) {
        PyErr_SetString(PyExc_TypeError, "OdbBackend takes no keyword arguments");
        return -1;
    }

    // Create the C backend
    pgit_odb_backend *custom_backend = &self->custom;
    // Keep the owning Odb if __init__ runs again after add_backend
    git_odb *odb = self->kind == ODB_BACKEND_CUSTOM ? custom_backend->backend.odb : NULL;
    memset(custom_backend, 0, sizeof(*custom_backend));
    custom_backend->backend.version = GIT_ODB_BACKEND_VERSION;
    custom_backend->backend.odb = odb;

    // Fill the member methods
    custom_backend->backend.free = pgit_odb_backend_free;
    custom_backend->backend.read = pgit_odb_backend_read;
    custom_backend->backend.read_prefix = pgit_odb_backend_read_prefix;
    custom_backend->backend.read_header = pgit_odb_backend_read_header;
    custom_backend->backend.write = pgit_odb_backend_write;
    custom_backend->backend.exists = pgit_odb_backend_exists;
    custom_backend->backend.exists_prefix = pgit_odb_backend_exists_prefix;
    custom_backend->backend.refresh = pgit_odb_backend_refresh;
//  custom_backend->backend.writepack = pgit_odb_backend_writepack;
//  custom_backend->backend.freshen = pgit_odb_backend_freshen;
//  custom_backend->backend.writestream = pgit_odb_backend_writestream;
//  custom_backend->backend.readstream = pgit_odb_backend_readstream;
    if (PyObject_HasAttrString((PyObject *)self, "__iter__"))
        custom_backend->backend.foreach = pgit_odb_backend_foreach;

    // Cross reference (don't incref because it's something internal)
    custom_backend->py_backend = (PyObject *)self;
    self->kind = ODB_BACKEND_CUSTOM;

    return 0;
}

/* True for backends implemented in Python (OdbBackend subclasses). */
int
backend_is_custom(OdbBackend *self)
{
    return self->kind == ODB_BACKEND_CUSTOM;
}

/*
 * Custom backends embed their pgit_odb_backend. If one was added to an Odb,
 * that Odb held a reference to this object until git_odb_free released it
 * in pgit_odb_backend_free, so libgit2 no longer uses the struct here.
 */
void
OdbBackend_dealloc(OdbBackend *self)
{
    if (self->kind == ODB_BACKEND_BUILTIN)
        // Wrapper from Odb.backends: the backend is owned by parent
        Py_CLEAR(self->builtin.parent);

    Py_TYPE(self)->tp_free((PyObject *) self);
}

static int
OdbBackend_build_as_iter(const git_oid *oid, void *accum)
{
    int err;

    PyObject *py_oid = git_oid_to_python(oid);
    if (py_oid == NULL)
        return GIT_EUSER;

    err = PyList_Append((PyObject*)accum, py_oid);
    Py_DECREF(py_oid);

    if (err < 0)
        return GIT_EUSER;

    return 0;
}

PyObject *
OdbBackend_as_iter(OdbBackend *self)
{
    PyObject *accum = PyList_New(0);
    if (accum == NULL)
        return NULL;

    int err = OdbBackend_backend(self)->foreach(OdbBackend_backend(self), OdbBackend_build_as_iter, (void*)accum);
    if (err == GIT_EUSER && PyErr_Occurred()) {
        Py_DECREF(accum);
        return NULL;
    }
    if (err == GIT_EUSER)
        err = GIT_ERROR;

    if (err < 0) {
        Py_DECREF(accum);
        return Error_set(err);
    }

    PyObject *iter = PyObject_GetIter(accum);
    Py_DECREF(accum);
    return iter;
}

PyDoc_STRVAR(OdbBackend_read__doc__,
    "read(oid) -> (type, data)\n"
    "\n"
    "Read raw object data from this odb backend.\n");

PyObject *
OdbBackend_read(OdbBackend *self, PyObject *py_hex)
{
    int err;
    git_oid oid;
    git_object_t type;
    size_t len, size;
    void *data;

    if (OdbBackend_backend(self)->read == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    len = py_oid_to_git_oid(py_hex, &oid);
    if (len == 0)
        return NULL;

    err = OdbBackend_backend(self)->read(&data, &size, &type, OdbBackend_backend(self), &oid);
    if (err != 0) {
        Error_set_oid(err, &oid, len);
        return NULL;
    }

    PyObject *tuple = Py_BuildValue("(ny#)", type, data, size);

    git_odb_backend_data_free(OdbBackend_backend(self), data);

    return tuple;
}

PyDoc_STRVAR(OdbBackend_read_prefix__doc__,
    "read_prefix(oid: Oid) -> tuple[int, bytes, Oid]\n"
    "\n"
    "Read raw object data from this odb backend based on an oid prefix.\n"
    "The returned tuple contains (type, data, oid).");

PyObject *
OdbBackend_read_prefix(OdbBackend *self, PyObject *py_hex)
{
    int err;
    git_oid oid, oid_out;
    git_object_t type;
    size_t len, size;
    void *data;

    if (OdbBackend_backend(self)->read_prefix == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    len = py_oid_to_git_oid(py_hex, &oid);
    if (len == 0)
        return NULL;

    err = OdbBackend_backend(self)->read_prefix(&oid_out, &data, &size, &type, OdbBackend_backend(self), &oid, len);
    if (err != 0) {
        if (err == GIT_EUSER && PyErr_Occurred())
            return NULL;
        return Error_set_oid(err, &oid, len);
    }

    PyObject *py_oid_out = git_oid_to_python(&oid_out);
    if (py_oid_out == NULL)
        return Error_set_exc(PyExc_MemoryError);

    PyObject *tuple = Py_BuildValue("(ny#N)", type, data, size, py_oid_out);

    git_odb_backend_data_free(OdbBackend_backend(self), data);

    return tuple;
}

PyDoc_STRVAR(OdbBackend_read_header__doc__,
    "read_header(oid) -> (type, len)\n"
    "\n"
    "Read raw object header from this odb backend.");

PyObject *
OdbBackend_read_header(OdbBackend *self, PyObject *py_hex)
{
    int err;
    size_t len;
    git_object_t type;
    git_oid oid;

    if (OdbBackend_backend(self)->read_header == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    len = py_oid_to_git_oid(py_hex, &oid);
    if (len == 0)
        return NULL;

    err = OdbBackend_backend(self)->read_header(&len, &type, OdbBackend_backend(self), &oid);
    if (err != 0) {
        Error_set_oid(err, &oid, len);
        return NULL;
    }

    return Py_BuildValue("(nN)", type, PyLong_FromSize_t(len));
}

PyDoc_STRVAR(OdbBackend_exists__doc__,
    "exists(oid: Oid) -> bool\n"
    "\n"
    "Returns true if the given oid can be found in this odb.");

PyObject *
OdbBackend_exists(OdbBackend *self, PyObject *py_hex)
{
    int result;
    size_t len;
    git_oid oid;

    if (OdbBackend_backend(self)->exists == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    len = py_oid_to_git_oid(py_hex, &oid);
    if (len == 0)
        return NULL;

    result = OdbBackend_backend(self)->exists(OdbBackend_backend(self), &oid);
    if (result < 0)
        return Error_set(result);
    else if (result == 0)
        Py_RETURN_FALSE;
    else
        Py_RETURN_TRUE;
}

PyDoc_STRVAR(OdbBackend_exists_prefix__doc__,
    "exists_prefix(partial_id: Oid) -> Oid\n"
    "\n"
    "Given a partial oid, returns the full oid. Raises KeyError if not found,\n"
    "or ValueError if ambiguous.");

PyObject *
OdbBackend_exists_prefix(OdbBackend *self, PyObject *py_hex)
{
    int result;
    size_t len;
    git_oid oid;

    if (OdbBackend_backend(self)->exists_prefix == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    len = py_oid_to_git_oid(py_hex, &oid);
    if (len == 0)
        return NULL;

    git_oid out;
    result = OdbBackend_backend(self)->exists_prefix(&out, OdbBackend_backend(self), &oid, len);

    if (result < 0) {
        if (result == GIT_EUSER && PyErr_Occurred())
            return NULL;
        return Error_set(result);
    }

    return git_oid_to_python(&out);
}

PyDoc_STRVAR(OdbBackend_refresh__doc__,
    "refresh()\n"
    "\n"
    "If the backend supports a refreshing mechanism, this function will invoke\n"
    "it. However, the backend implementation should try to stay up-to-date as\n"
    "much as possible by itself as libgit2 will not automatically invoke this\n"
    "function. For instance, a potential strategy for the backend\n"
    "implementation to utilize this could be internally calling the refresh\n"
    "function on failed lookups.");

PyObject *
OdbBackend_refresh(OdbBackend *self)
{
    if (OdbBackend_backend(self)->refresh == NULL)
        Py_RETURN_NOTIMPLEMENTED;

    OdbBackend_backend(self)->refresh(OdbBackend_backend(self));
    Py_RETURN_NONE;
}

/*
 * TODO:
 * - write
 * - writepack
 * - writestream
 * - readstream
 * - freshen
 */
static PyMethodDef OdbBackend_methods[] = {
    METHOD(OdbBackend, read, METH_O),
    METHOD(OdbBackend, read_prefix, METH_O),
    METHOD(OdbBackend, read_header, METH_O),
    METHOD(OdbBackend, exists, METH_O),
    METHOD(OdbBackend, exists_prefix, METH_O),
    METHOD(OdbBackend, refresh, METH_NOARGS),
    {NULL}
};

PyDoc_STRVAR(OdbBackend__doc__, "Object database backend.");

PyTypeObject OdbBackendType = {
    PyVarObject_HEAD_INIT(NULL, 0)
    "_pygit2.OdbBackend",                      /* tp_name           */
    sizeof(OdbBackend),                        /* tp_basicsize      */
    0,                                         /* tp_itemsize       */
    (destructor)OdbBackend_dealloc,            /* tp_dealloc        */
    0,                                         /* tp_print          */
    0,                                         /* tp_getattr        */
    0,                                         /* tp_setattr        */
    0,                                         /* tp_compare        */
    0,                                         /* tp_repr           */
    0,                                         /* tp_as_number      */
    0,                                         /* tp_as_sequence    */
    0,                                         /* tp_as_mapping     */
    0,                                         /* tp_hash           */
    0,                                         /* tp_call           */
    0,                                         /* tp_str            */
    0,                                         /* tp_getattro       */
    0,                                         /* tp_setattro       */
    0,                                         /* tp_as_buffer      */
    Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE,  /* tp_flags          */
    OdbBackend__doc__,                         /* tp_doc            */
    0,                                         /* tp_traverse       */
    0,                                         /* tp_clear          */
    0,                                         /* tp_richcompare    */
    0,                                         /* tp_weaklistoffset */
    (getiterfunc)OdbBackend_as_iter,           /* tp_iter           */
    0,                                         /* tp_iternext       */
    OdbBackend_methods,                        /* tp_methods        */
    0,                                         /* tp_members        */
    0,                                         /* tp_getset         */
    0,                                         /* tp_base           */
    0,                                         /* tp_dict           */
    0,                                         /* tp_descr_get      */
    0,                                         /* tp_descr_set      */
    0,                                         /* tp_dictoffset     */
    (initproc)OdbBackend_init,                 /* tp_init           */
    0,                                         /* tp_alloc          */
    0,                                         /* tp_new            */
};

/*
 * Return a Python object for a backend owned by parent:
 * - Custom backend: the original Python object, with its real class.
 * - Built-in backend: a wrapper that keeps parent, and with it the
 *   git_odb_backend, alive.
 */
PyObject *
wrap_odb_backend(git_odb_backend *odb_backend, Odb *parent)
{
    if (odb_backend->read == pgit_odb_backend_read) {
        PyObject *py_backend = ((pgit_odb_backend *)odb_backend)->py_backend;
        Py_INCREF(py_backend);
        return py_backend;
    }

    OdbBackend *wrapper = PyObject_New(OdbBackend, &OdbBackendType);
    if (wrapper == NULL)
        return NULL;

    wrapper->kind = ODB_BACKEND_BUILTIN;
    wrapper->builtin.odb_backend = odb_backend;
    Py_INCREF(parent);
    wrapper->builtin.parent = parent;

    return (PyObject *)wrapper;
}

/*
 * Shared dealloc for the built-in backends (pack and loose), whose
 * git_odb_backend is allocated and freed by libgit2.
 *
 * - Added to an Odb: the Odb owns the git_odb_backend and frees it in
 *   git_odb_free, so only release our reference to the Odb.
 * - Never added (parent is NULL): nobody else owns the
 *   git_odb_backend, so free it here.
 */
static void
OdbBackend_builtin_dealloc(OdbBackend *self)
{
    if (self->builtin.parent != NULL) {
        // backend is owned by parent Odb
        Py_CLEAR(self->builtin.parent);
    } else if (self->builtin.odb_backend != NULL) {
        // Not yet added, so free the backend here (NULL if init failed)
        self->builtin.odb_backend->free(self->builtin.odb_backend);
        self->builtin.odb_backend = NULL;
    }

    Py_TYPE(self)->tp_free((PyObject *)self);
}

static void
OdbBackendPack_dealloc(OdbBackendPack *self)
{
    OdbBackend_builtin_dealloc(&self->super);
}

static void
OdbBackendLoose_dealloc(OdbBackendLoose *self)
{
    OdbBackend_builtin_dealloc(&self->super);
}

PyDoc_STRVAR(OdbBackendPack__doc__, "Object database backend for packfiles.");

int
OdbBackendPack_init(OdbBackendPack *self, PyObject *args, PyObject *kwds)
{
    if (kwds && PyDict_Size(kwds) > 0) {
        PyErr_SetString(PyExc_TypeError, "OdbBackendPack takes no keyword arguments");
        return -1;
    }

    PyObject *py_path;
    if (!PyArg_ParseTuple(args, "O", &py_path))
        return -1;

    PyObject *tvalue;
    char *path = pgit_borrow_fsdefault(py_path, &tvalue);
    if (path == NULL)
        return -1;

    int err = git_odb_backend_pack(&self->super.builtin.odb_backend, path, NULL);
    Py_DECREF(tvalue);
    if (err) {
        Error_set(err);
        return -1;
    }

    return 0;
}

PyTypeObject OdbBackendPackType = {
    PyVarObject_HEAD_INIT(NULL, 0)
    "_pygit2.OdbBackendPack",                  /* tp_name           */
    sizeof(OdbBackendPack),                    /* tp_basicsize      */
    0,                                         /* tp_itemsize       */
    (destructor)OdbBackendPack_dealloc,        /* tp_dealloc        */
    0,                                         /* tp_print          */
    0,                                         /* tp_getattr        */
    0,                                         /* tp_setattr        */
    0,                                         /* tp_compare        */
    0,                                         /* tp_repr           */
    0,                                         /* tp_as_number      */
    0,                                         /* tp_as_sequence    */
    0,                                         /* tp_as_mapping     */
    0,                                         /* tp_hash           */
    0,                                         /* tp_call           */
    0,                                         /* tp_str            */
    0,                                         /* tp_getattro       */
    0,                                         /* tp_setattro       */
    0,                                         /* tp_as_buffer      */
    Py_TPFLAGS_DEFAULT,                        /* tp_flags          */
    OdbBackendPack__doc__,                     /* tp_doc            */
    0,                                         /* tp_traverse       */
    0,                                         /* tp_clear          */
    0,                                         /* tp_richcompare    */
    0,                                         /* tp_weaklistoffset */
    0,                                         /* tp_iter           */
    0,                                         /* tp_iternext       */
    0,                                         /* tp_methods        */
    0,                                         /* tp_members        */
    0,                                         /* tp_getset         */
    &OdbBackendType,                           /* tp_base           */
    0,                                         /* tp_dict           */
    0,                                         /* tp_descr_get      */
    0,                                         /* tp_descr_set      */
    0,                                         /* tp_dictoffset     */
    (initproc)OdbBackendPack_init,             /* tp_init           */
    0,                                         /* tp_alloc          */
    0,                                         /* tp_new            */
};

PyDoc_STRVAR(OdbBackendLoose__doc__,
        "OdbBackendLoose(objects_dir, compression_level,"
        " do_fsync, dir_mode=0, file_mode=0)\n"
        "\n"
        "Object database backend for loose objects.\n"
        "\n"
        "Parameters:\n"
        "\n"
        "objects_dir\n"
        "    path to top-level object dir on disk\n"
        "\n"
        "compression_level\n"
        "    zlib compression level to use\n"
        "\n"
        "do_fsync\n"
        "    true to fsync() after writing\n"
        "\n"
        "dir_mode\n"
        "    mode for new directories, or 0 for default\n"
        "\n"
        "file_mode\n"
        "    mode for new files, or 0 for default");

int
OdbBackendLoose_init(OdbBackendLoose *self, PyObject *args, PyObject *kwds)
{
    if (kwds && PyDict_Size(kwds) > 0) {
        PyErr_SetString(PyExc_TypeError, "OdbBackendLoose takes no keyword arguments");
        return -1;
    }

    PyObject *py_path;
    int compression_level, do_fsync;
    unsigned int dir_mode = 0, file_mode = 0;
    if (!PyArg_ParseTuple(args, "Oip|II", &py_path, &compression_level,
                          &do_fsync, &dir_mode, &file_mode))
        return -1;

    PyObject *tvalue;
    char *path = pgit_borrow_fsdefault(py_path, &tvalue);
    if (path == NULL)
        return -1;

    git_odb_backend_loose_options opts = GIT_ODB_BACKEND_LOOSE_OPTIONS_INIT;
    opts.compression_level = compression_level;
    opts.dir_mode = dir_mode;
    opts.file_mode = file_mode;
    opts.oid_type = GIT_OID_SHA1;
    if (do_fsync)
        opts.flags |= GIT_ODB_BACKEND_LOOSE_FSYNC;

    int err = git_odb_backend_loose(&self->super.builtin.odb_backend, path, &opts);
    Py_DECREF(tvalue);
    if (err) {
        Error_set(err);
        return -1;
    }

    return 0;
}

PyTypeObject OdbBackendLooseType = {
    PyVarObject_HEAD_INIT(NULL, 0)
    "_pygit2.OdbBackendLoose",                 /* tp_name           */
    sizeof(OdbBackendLoose),                   /* tp_basicsize      */
    0,                                         /* tp_itemsize       */
    (destructor)OdbBackendLoose_dealloc,       /* tp_dealloc        */
    0,                                         /* tp_print          */
    0,                                         /* tp_getattr        */
    0,                                         /* tp_setattr        */
    0,                                         /* tp_compare        */
    0,                                         /* tp_repr           */
    0,                                         /* tp_as_number      */
    0,                                         /* tp_as_sequence    */
    0,                                         /* tp_as_mapping     */
    0,                                         /* tp_hash           */
    0,                                         /* tp_call           */
    0,                                         /* tp_str            */
    0,                                         /* tp_getattro       */
    0,                                         /* tp_setattro       */
    0,                                         /* tp_as_buffer      */
    Py_TPFLAGS_DEFAULT,                        /* tp_flags          */
    OdbBackendLoose__doc__,                    /* tp_doc            */
    0,                                         /* tp_traverse       */
    0,                                         /* tp_clear          */
    0,                                         /* tp_richcompare    */
    0,                                         /* tp_weaklistoffset */
    0,                                         /* tp_iter           */
    0,                                         /* tp_iternext       */
    0,                                         /* tp_methods        */
    0,                                         /* tp_members        */
    0,                                         /* tp_getset         */
    &OdbBackendType,                           /* tp_base           */
    0,                                         /* tp_dict           */
    0,                                         /* tp_descr_get      */
    0,                                         /* tp_descr_set      */
    0,                                         /* tp_dictoffset     */
    (initproc)OdbBackendLoose_init,            /* tp_init           */
    0,                                         /* tp_alloc          */
    0,                                         /* tp_new            */
};
