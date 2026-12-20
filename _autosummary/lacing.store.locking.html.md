# lacing.store.locking

Named exclusive locks for stores: the mechanisms behind `store.lock(key)`.

`IntervalAnnotationStore.lock(key)` is an exclusive context manager scoped to
one store (for `PostgresStore`: one `(owner, project)`). Each backend picks
the narrowest mechanism that excludes every holder that can reach the same
data: a process-local lock for `MemoryStore`, a file lock beside the database
for `SqliteStore` (excludes other processes on the host too), a Postgres
advisory lock for `PostgresStore` (excludes other hosts).

Locks are *not* re-entrant: taking a lock you already hold blocks forever.

[`KeyedTurn`](#lacing.store.locking.KeyedTurn) is the same exclusion as a *turn* a caller takes and gives
back: a per-key turn across threads and processes, with a blocking acquire for
worker threads, a non-blocking one, and an `async` acquire an event loop polls
without holding a thread (lacing#194).

### Module Attributes

| [`KEY_DIGEST_BYTES`](#lacing.store.locking.KEY_DIGEST_BYTES)   | Bytes of the blake2b digest used to name a key (file name / advisory id).                                                 |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_TURN_POLL_S`](#lacing.store.locking.DFLT_TURN_POLL_S)   | Seconds between tries of another process's hold on a turn.                                                                |
| [`WRITE_LOCK_KEY`](#lacing.store.locking.WRITE_LOCK_KEY)     | Name of the store lock every writer of a store's data holds ([`writing()`](#lacing.store.locking.writing)). |
| [`write_lock`](#lacing.store.locking.write_lock)         | The in-process lock of stores that cannot be told apart (an in-memory store, any other object): one for all of them.      |

### Functions

| [`advisory_lock_id`](#lacing.store.locking.advisory_lock_id)(\*parts)                 | A signed 64-bit integer for `parts`: the argument of `pg_advisory_lock`.                                                                                                                                                                           |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`file_lock`](#lacing.store.locking.file_lock)(path)                           | Exclusive lock on `path` (created if missing), held for the `with` block.                                                                                                                                                                          |
| [`key_digest`](#lacing.store.locking.key_digest)(\*parts)                       | Stable digest of `parts` (length-prefixed, so `("a", "bc") != ("ab", "c")`).                                                                                                                                                                       |
| [`keyed_turn`](#lacing.store.locking.keyed_turn)(directory, key, \*[, name_of]) | The one [`KeyedTurn`](#lacing.store.locking.KeyedTurn) per `(directory, key)` in this process: every caller that takes a key's turn must share one, or their thread locks would not order them.                                        |
| [`sidecar_lock_path`](#lacing.store.locking.sidecar_lock_path)(db_path, key)           | Lock file for `key` beside the database at `db_path`: beside the real file, so two paths to one database (a symlink, `..`) share the lock (lacing#235).                                                                                            |
| [`store_identity`](#lacing.store.locking.store_identity)(store)                     | What two store objects over the same data share, when it can be told: the real path of the file of a file-backed store, or the connection and `(owner, project)` of a Postgres one; `None` for a store that is only itself (in memory, any other). |
| [`turn_file_name`](#lacing.store.locking.turn_file_name)(key)                       | The lock file a [`KeyedTurn`](#lacing.store.locking.KeyedTurn) of `key` holds: its digest, so a key may hold any character (an email, a path) and never names a file itself.                                                           |
| [`write_lock_for`](#lacing.store.locking.write_lock_for)(store)                     | The in-process write lock of `store`'s data: one per [`store_identity()`](#lacing.store.locking.store_identity), so a slow writer of one project does not stall the writers of another (lacing#235).                                        |
| [`writing`](#lacing.store.locking.writing)(store)                            | Hold `store`'s write lock across a read, check, write and op-log append.                                                                                                                                                                           |

### Classes

| [`KeyedTurn`](#lacing.store.locking.KeyedTurn)(directory, key, \*[, name_of, poll_s])   | One key's turn, ordered across this process's threads and every process that shares `directory`.   |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`NamedLocks`](#lacing.store.locking.NamedLocks)()                                       | Process-local named exclusive locks (a registry of `threading.Lock`).                              |

### lacing.store.locking.DFLT_TURN_POLL_S *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.05*

Seconds between tries of another process’s hold on a turn.

### lacing.store.locking.KEY_DIGEST_BYTES *= 8*

Bytes of the blake2b digest used to name a key (file name / advisory id).

### *class* lacing.store.locking.KeyedTurn(directory, key, \*, name_of=<function turn_file_name>, poll_s=0.05)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One key’s turn, ordered across this process’s threads and every process
that shares `directory`.

A thread lock orders this process’s callers; an exclusive `flock` on
`directory/<name_of(key)>` orders them against other processes. The kernel
releases an `flock` when its holder dies, so a crashed process never leaves a
turn held. Without `fcntl` (not POSIX) the turn is the thread lock alone.

**It fails closed**: when the lock file cannot be made (an unwritable
directory), taking the turn raises `OSError` rather than running unordered.

Three ways to take it: [`acquire()`](#lacing.store.locking.KeyedTurn.acquire) (blocking, with a `timeout`),
[`try_acquire()`](#lacing.store.locking.KeyedTurn.try_acquire) (never blocks) and [`acquire_async()`](#lacing.store.locking.KeyedTurn.acquire_async) (polls
[`try_acquire()`](#lacing.store.locking.KeyedTurn.try_acquire) from an event loop, so a cancelled waiter holds nothing).
Not re-entrant; [`release()`](#lacing.store.locking.KeyedTurn.release) gives it back. As a context manager it is the
blocking acquire.

```pycon
>>> import tempfile
>>> turn = KeyedTurn(tempfile.mkdtemp(), "alice@example.com")
>>> turn.try_acquire(), turn.try_acquire()
(True, False)
>>> turn.release(); turn.try_acquire()
True
>>> turn.release()
```

#### acquire(timeout=-1)

Take the turn within `timeout` seconds (negative, infinite or `None`:
as long as it takes); `False` when it is still held.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *async* acquire_async(`*`, poll_s=None, deadline_s=None)

Take the turn from an event loop: [`try_acquire()`](#lacing.store.locking.KeyedTurn.try_acquire) every `poll_s`
(default the turn’s), for at most `deadline_s` seconds (`None`: until
taken). Nothing is held across an `await`, so a cancelled waiter holds
nothing.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *property* path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The lock file this turn holds.

#### release()

Give the turn back, to this process’s next caller and to other processes.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### try_acquire()

Take the turn now, or `False` when it is held; never blocks.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *class* lacing.store.locking.NamedLocks

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Process-local named exclusive locks (a registry of `threading.Lock`).

### lacing.store.locking.WRITE_LOCK_KEY *= 'lacing-writes'*

Name of the store lock every writer of a store’s data holds ([`writing()`](#lacing.store.locking.writing)).

### lacing.store.locking.advisory_lock_id(\*parts)

A signed 64-bit integer for `parts`: the argument of `pg_advisory_lock`.

```pycon
>>> advisory_lock_id("o", "p", "k") == advisory_lock_id("o", "p", "k")
True
>>> advisory_lock_id("o", "p", "k") != advisory_lock_id("o", "p", "other")
True
>>> -2**63 <= advisory_lock_id("o", "p", "k") < 2**63
True
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### lacing.store.locking.file_lock(path)

Exclusive lock on `path` (created if missing), held for the `with` block.

A fresh file descriptor per call, so threads of one process exclude each
other as well as other processes. The kernel drops the lock if the holder
dies. The lock file is left in place (removing it would race a waiter).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]

### lacing.store.locking.key_digest(\*parts)

Stable digest of `parts` (length-prefixed, so `("a", "bc") != ("ab", "c")`).

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)

### lacing.store.locking.keyed_turn(directory, key, \*, name_of=<function turn_file_name>)

The one [`KeyedTurn`](#lacing.store.locking.KeyedTurn) per `(directory, key)` in this process: every
caller that takes a key’s turn must share one, or their thread locks would not
order them. Kept for the process’s life, so the map is bounded by the number
of distinct keys.

* **Return type:**
  [`KeyedTurn`](#lacing.store.locking.KeyedTurn)

### lacing.store.locking.sidecar_lock_path(db_path, key)

Lock file for `key` beside the database at `db_path`: beside the real file, so
two paths to one database (a symlink, `..`) share the lock (lacing#235).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.store.locking.store_identity(store)

What two store objects over the same data share, when it can be told: the real path
of the file of a file-backed store, or the connection and `(owner, project)` of a
Postgres one; `None` for a store that is only itself (in memory, any other).

* **Return type:**
  [`Hashable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Hashable) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### lacing.store.locking.turn_file_name(key)

The lock file a [`KeyedTurn`](#lacing.store.locking.KeyedTurn) of `key` holds: its digest, so a key may
hold any character (an email, a path) and never names a file itself.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### lacing.store.locking.write_lock *= <unlocked \_thread.RLock object owner=0 count=0>*

The in-process lock of stores that cannot be told apart (an in-memory store, any other
object): one for all of them. Stores with an identity have their own ([`write_lock_for()`](#lacing.store.locking.write_lock_for)).

### lacing.store.locking.write_lock_for(store)

The in-process write lock of `store`’s data: one per [`store_identity()`](#lacing.store.locking.store_identity), so a
slow writer of one project does not stall the writers of another (lacing#235). A store
with no identity shares [`write_lock`](#lacing.store.locking.write_lock). Kept for the process’s life: the map is
bounded by the number of distinct files and projects.

* **Return type:**
  [`RLock`](https://docs.python.org/3/library/threading.html#threading.RLock)

### lacing.store.locking.writing(store)

Hold `store`’s write lock across a read, check, write and op-log append.

Every writer of a store’s data holds it: the server’s mutating routes, its
MCP tools, the worker’s processors (lacing#226), so an `If-Match` check
cannot be overtaken and the op-log keeps the order of the writes. Two locks,
taken in this order: the in-process one of the store’s data ([`write_lock_for()`](#lacing.store.locking.write_lock_for):
per file or per project, so other projects of the process are not held up) for the
threads of this process, then `store.lock(WRITE_LOCK_KEY)` for other processes on the
same data (its reach is the backend’s: other processes on the host for a
`SqliteStore` file, every client of the database for `PostgresStore`). Re-entrant
within a thread, and across store objects over the same data (two `SqliteStore` on one
file nested in one thread take the file lock once), though `store.lock` is not.
A store without `lock` gets the in-process half alone. Do not nest `writing` of two
different stores in opposite orders from two threads: each would wait on the other.

Hold it in a coroutine only around code with no `await`: the thread’s lock
would let another coroutine of the same loop in. The wait itself blocks the
thread, so on an event loop’s thread it stalls the loop while another thread
or process holds the lock.

```pycon
>>> from lacing.store import MemoryStore
>>> store = MemoryStore()
>>> with writing(store):
...     with writing(store):  # nested: no deadlock
...         pass
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`None`](https://docs.python.org/3/builtins/constants.html#None)]
