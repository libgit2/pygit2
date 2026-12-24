typedef enum {
	GIT_OID_SHA1 = 1,
	GIT_OID_SHA256 = 2,
} git_oid_t;

typedef struct git_oid {
	unsigned char type;
	unsigned char id[32];
} git_oid;

int git_oid_from_raw(git_oid *out, const unsigned char *raw, git_oid_t type);

// This should go to net.h but due to h_order in _run.py, ffi won't compile properly.
typedef struct git_remote_head {
        int local;
        git_oid oid;
        git_oid loid;
        char *name;
        char *symref_target;
} git_remote_head;
