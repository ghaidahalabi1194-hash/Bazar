# Bazar.com

## System Design Document

**Distributed Operating Systems – Fall 2026**

**Prepared by:**

- Ghaidaa Halabi
- Dina Hanna

**An-Najah National University**

---
# Bazar.com - System Design Document

## 1. Introduction

Bazar.com is a distributed online bookstore developed for the Distributed Operating Systems course. It supports book browsing, information lookup, and purchases using distributed services, replicated databases, caching, and load balancing to improve consistency and fault tolerance.

## 2. System Architecture

The system consists of five Docker services:

- **Frontend:** Handles client requests and communicates with backend services.
- **Catalog Server 1:** Primary Catalog replica.
- **Catalog Server 2:** Backup Catalog replica.
- **Order Server 1:** Primary Order replica.
- **Order Server 2:** Backup Order replica.

| Service | Port |
|---|---:|
| Frontend | 5000 |
| Catalog Server 1 | 5001 |
| Order Server 1 | 5002 |
| Catalog Server 2 | 5003 |
| Order Server 2 | 5004 |


### 2.1 System Architecture Diagram

The following diagram illustrates the main components of Bazar.com and the communication between the Frontend, Catalog replicas, and Order replicas.

```mermaid
flowchart TB
    U["Client / CLI"]
    FE["Frontend Server<br/>Port 5000"]
    CACHE[("LRU Cache<br/>Capacity: 3 Books")]

    subgraph CATALOG["Catalog Replication"]
        C1["Catalog Server 1<br/>PRIMARY<br/>Port 5001"]
        C2["Catalog Server 2<br/>BACKUP<br/>Port 5003"]
        C1 -->|"Synchronous Data Replication"| C2
        C2 -->|"Forward Write Requests"| C1
    end

    subgraph ORDER["Order Replication"]
        O1["Order Server 1<br/>PRIMARY<br/>Port 5002"]
        O2["Order Server 2<br/>BACKUP<br/>Port 5004"]
        O1 -->|"Order Replication"| O2
        O2 -->|"Forward Purchase Requests"| O1
    end

    U --> FE
    FE <--> CACHE
    FE -->|"Round-Robin Requests"| C1
    FE -->|"Round-Robin Requests"| C2
    FE -->|"Purchase Requests"| O1
    FE -->|"Purchase Requests"| O2
    O1 -->|"Stock Reservation"| C1
    C1 -->|"Cache Invalidation"| FE

    style FE fill:#dce9f7,stroke:#315b85,color:#172b43
    style CACHE fill:#f8e8c9,stroke:#a87924,color:#493719
    style C1 fill:#dceede,stroke:#39734a,color:#183c23
    style C2 fill:#e9f2e9,stroke:#66866b,color:#243d28
    style O1 fill:#dceede,stroke:#39734a,color:#183c23
    style O2 fill:#e9f2e9,stroke:#66866b,color:#243d28
```

*Figure 1. Bazar.com Distributed System Architecture.*

The Frontend acts as the entry point for client requests. It manages caching and distributes requests across backend replicas. The Catalog servers maintain replicated book information and stock, while the Order servers maintain replicated purchase records. The primary Order server communicates with the primary Catalog server to reserve available stock before recording a purchase.
Each replica maintains its own persistent database volume.

## 3. Catalog Replication

The Catalog uses a primary-backup replication model. Catalog Server 1 handles all writes, while Catalog Server 2 receives replicated updates. Reads can be handled by either replica, and writes received by the backup are forwarded to the primary.

A `WRITE_LOCK` serializes concurrent writes. Before modifying a book, the primary requests Frontend cache invalidation and blocks lookups for that book. It then updates its database and synchronously replicates the new price and quantity to the backup. After successful synchronization, the Frontend is notified to unblock lookups.

Book reservations use atomic SQL operations that decrease stock only when the available quantity is greater than zero, preventing overselling.

## 4. Frontend Caching and Load Balancing

The Frontend uses round-robin load balancing for Catalog and Order requests. Separate counters and locks coordinate request distribution.

Book information lookups use an in-memory LRU cache with a maximum capacity of three books:

- Cache hits return information without contacting the Catalog.
- Cache misses forward requests to a Catalog replica and store successful responses.
- When full, the least recently used entry is evicted.

Caching applies only to book information lookups. Search and purchase requests are forwarded to backend services.

### Cache Consistency

The system uses server-push invalidation through two internal REST endpoints:

- `POST /invalidate/{item_number}` removes the cached entry and blocks lookups.
- `POST /invalidate/{item_number}/complete` unblocks lookups after synchronization.

Per-book version numbers prevent outdated in-flight lookup responses from being inserted into the cache after invalidation. Caching can be enabled or disabled through `CACHE_ENABLED`. In both modes, invalidation coordination remains active.

Cache hits, misses, LRU eviction, invalidation, and round-robin distribution were tested successfully.

## 5. Order Replication and Idempotency

Order Server 1 is the primary, and Order Server 2 is the backup. Purchases received by the backup are forwarded to the primary. The primary reserves stock through the Catalog, saves the order locally, and replicates it to the backup.

Each Order replica has an independent database.

Purchase requests use an `Idempotency-Key` to prevent duplicate processing when clients retry requests. Reusing the same key for the same book does not create another order or reserve stock again.

In the end-to-end test through the Frontend, the same key was submitted twice. The book quantity decreased from 10 to 9 only once, and both Order databases contained exactly one record for that order ID.

## 6. Fault Tolerance and Recovery

### Order Backup Failure

When Order Server 2 is unavailable, Order Server 1 can save a purchase locally and report that replication is pending, returning HTTP 503. After the backup restarts, retrying with the same Idempotency-Key allows the primary to synchronize the pending order without creating a duplicate or reserving stock again.

This behavior was tested by stopping the backup, submitting a purchase, restarting the backup, and retrying the same request.

### Catalog Backup Failure

If Catalog replication fails during a write, the primary returns HTTP 503 and marks the affected book as unsynchronized. Frontend lookups for that book remain blocked to prevent stale information from being returned.

An administrator can recover the book using:

`POST /recover/{item_number}`

The recovery test stopped Catalog Server 2 and updated Book 1's price from 40 to 55. The primary reported the replication failure and Frontend lookups were blocked. After restarting the backup and executing recovery, both Catalog replicas and the Frontend returned the updated price of 55. The original price was then restored.

This design prioritizes consistency over availability for affected lookups. Catalog recovery requires manual intervention; automatic failover is not implemented.

## 7. Concurrent Operations

Concurrent purchase requests were tested through the Order Server. In one test, two purchases succeeded, stock decreased from 7 to 5, and both orders appeared in both Order databases.

A further test submitted five simultaneous purchase requests for Book 5 using different Idempotency-Keys. All five requests succeeded, stock decreased from 69 to 64, and all five orders were recorded exactly once in both Order databases.

Catalog concurrency was also tested by setting Book 2's quantity to one and submitting two simultaneous reservations through different Catalog replicas. Only one reservation succeeded. Both Catalog replicas and the Frontend subsequently reported quantity zero.

These tests demonstrate that the system prevents overselling, handles concurrent purchases, and maintains synchronized stock and order information.

## 8. Docker Deployment

The five services are deployed using Docker Compose. Separate volumes preserve each replica's database, and services communicate through Docker service names and internal ports.

From the parent directory containing the `Bazar-Dina` folder, start the system:

```bash
docker compose -f ./Bazar-Dina/docker-compose.yml up -d --build
```

Check service status:

```bash
docker compose -f ./Bazar-Dina/docker-compose.yml ps
```

Access the Frontend at `http://localhost:5000`.

Stop the services:

```bash
docker compose -f ./Bazar-Dina/docker-compose.yml down
```

## 9. Performance Evaluation

Measurements were collected in the local Docker environment. The cache lookup test used 30 iterations per measurement.

### Cache Performance

| Metric | Average Response Time |
|---|---:|
| Cache Hit | 17.541 ms |
| Cache Miss | 25.445 ms |
| Cache Disabled | 26.794 ms |
| Invalidation and Completion | 35.831 ms |

Cache hits were approximately 34.5% faster than requests with caching disabled. The invalidation measurement includes both the Frontend invalidation and completion requests.

![Performance Comparison](performance_comparison.png)

### Purchase Performance With and Without Caching

A separate experiment compared purchase response times with caching enabled and disabled. Each experiment performed 30 purchases for Book 5, starting with an initial stock quantity of 100.

The `CACHE_ENABLED` environment variable was explicitly configured and verified inside the Frontend container before each experiment. The stock quantity was reset to 100 before starting the second experiment.

| Measurement | Caching Enabled | Caching Disabled |
|---|---:|---:|
| Successful purchases | 30/30 | 30/30 |
| Average response time | 117.91 ms | 177.45 ms |
| Median response time | 116.06 ms | 176.18 ms |
| Minimum response time | 73.18 ms | 120.13 ms |
| Maximum response time | 168.70 ms | 271.31 ms |

![Purchase Performance With and Without Caching](purchase_cache_comparison.png)

The measured average response time was lower in the caching-enabled experiment. However, this difference cannot be directly attributed to caching because purchase operations use the backend purchase and replication paths rather than serving data from the Frontend cache.

Therefore, these results are presented as a comparison of the two experimental configurations, not as evidence that caching improves purchase performance.

All 60 purchase requests returned HTTP 200.

The generated measurement files are:

- `docs/purchase_performance_on.csv`
- `docs/purchase_performance_off.csv`
- `docs/purchase_cache_comparison.png`

### Additional Purchase Test

A separate 30-request purchase experiment through the Frontend produced the following results:

| Metric | Result |
|---|---:|
| Successful Purchases | 30 |
| Failed Purchases | 0 |
| Average Response Time | 114.81 ms |
| Median Response Time | 95.45 ms |
| Minimum Response Time | 66.31 ms |
| Maximum Response Time | 427.23 ms |

All requests returned HTTP 200. The original stock quantity was restored, and Catalog synchronization was verified.

![Purchase Performance Comparison](purchase_performance_comparison.png)

Detailed purchase measurements are available in `purchase_performance_results.csv`.

### Cache Consistency Test

Book 1 was first requested to populate the cache. Its price was then updated from 40 to 41 through the primary Catalog. The Frontend and both Catalog replicas returned the updated value. The original price was restored to 40, and quantity remained 3.

| Test Stage | Frontend | Catalog 1 | Catalog 2 |
|---|---:|---:|---:|
| Before update | 40 | 40 | 40 |
| After update | 41 | 41 | 41 |
| After restoration | 40 | 40 | 40 |

A further 30-iteration experiment measured update and invalidation time and the first read after each update.

| Metric | Average (ms) | Median (ms) |
|---|---:|---:|
| Catalog Update and Cache Invalidation | 71.57 | 64.38 |
| First Read After Update | 25.07 | 25.54 |

All iterations succeeded, and both Catalog replicas returned the updated price.

![Cache Consistency Performance](cache_consistency_comparison.png)

## 10. Design Trade-offs and Future Improvements

The primary-backup model simplifies write coordination but makes the primary a potential bottleneck and does not provide automatic failover. Synchronous replication improves consistency but increases response time and depends on backup availability.

The in-memory cache improves read performance but is lost when the Frontend restarts. Its limited capacity reduces memory usage, while LRU eviction prioritizes recently accessed books. The Catalog write lock prevents conflicting updates but limits write parallelism.

Cache invalidation and lookup blocking help prevent stale data, but add communication overhead and may temporarily reduce availability during failures. Catalog recovery currently relies on in-memory tracking and manual intervention.

Possible improvements include:

- Automatic primary failover and Catalog recovery.
- Persistent tracking and retry queues for incomplete replication.
- Stronger monitoring and authentication between services.
- Configurable cache capacity.
- Idempotent Catalog reservation and release operations.
- Additional stress testing under heavier workloads.

## 11. Conclusion

Bazar.com demonstrates distributed services, primary-backup replication, caching, load balancing, concurrency control, and fault-tolerance mechanisms. The implementation supports replicated Catalog and Order services, prevents duplicate purchase processing, handles concurrent reservations, and provides recovery procedures for temporary backup failures.

The performance results show that caching improves book lookup response times, while purchase operations continue to depend on backend processing and replication.