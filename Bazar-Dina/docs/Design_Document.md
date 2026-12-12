# Bazar.com - System Design Document

## 1. Introduction

Bazar.com is a distributed online bookstore system developed as part of the Distributed Operating Systems course.

The system allows users to browse books, view book information, and purchase books. It uses distributed services and replicated databases to improve availability, consistency, and fault tolerance.

## 2. System Architecture

The system consists of five Docker services:

- **Frontend Server:** Handles user requests and communicates with the Catalog and Order services.
- **Catalog Server 1:** Primary Catalog replica that handles catalog updates.
- **Catalog Server 2:** Backup Catalog replica that receives replicated updates.
- **Order Server 1:** Primary Order replica that processes purchases.
- **Order Server 2:** Backup Order replica that receives replicated orders.

### Service Ports

| Service | Port |
|---|---:|
| Frontend | 5000 |
| Catalog Server 1 | 5001 |
| Order Server 1 | 5002 |
| Catalog Server 2 | 5003 |
| Order Server 2 | 5004 |

Each replica uses its own database volume to maintain independent persistent data.

## 3. Catalog Replication

## 3. Catalog Replication

The Catalog service uses a primary-backup replication model with synchronous replication.

- Catalog Server 1 acts as the primary replica.
- Catalog Server 2 acts as the backup replica.
- Read requests can be handled by either replica.
- Write operations are handled exclusively by the primary replica.
- Write requests received by the backup are forwarded to the primary.

The primary uses a write lock (`WRITE_LOCK`) to serialize concurrent write operations and prevent race conditions.

Before modifying catalog data, the primary sends an invalidation request to the Frontend to remove the affected cache entry and temporarily block lookups for that book.

After updating its local database, the primary synchronously replicates the updated price and quantity to the backup. The backup also sends an invalidation request before modifying its database.

Once both replicas are synchronized, the primary notifies the Frontend to unblock lookups.

Book reservations use atomic SQL operations that decrement the available quantity only when it is greater than zero. This prevents overselling when multiple customers attempt to purchase the same book concurrently.

This design maintains replica consistency and protects the Frontend from returning stale cached information during catalog updates.

## 4. Frontend Caching and Load Balancing

## 4. Frontend Caching and Load Balancing

The Frontend uses round-robin load balancing to distribute requests between the Catalog and Order replicas. Separate counters are maintained for each service, and locks protect these counters during concurrent requests.

The Frontend implements an in-memory Least Recently Used (LRU) cache with a maximum capacity of three books.

- A cache hit returns book information directly from the Frontend without contacting a Catalog replica.
- A cache miss forwards the request to a Catalog replica and stores the returned information in the cache.
- When the cache is full, the least recently accessed book is evicted.
- Accessing an existing cached book marks it as the most recently used entry.

Caching is applied only to book information lookup requests. Search and purchase requests are forwarded to the corresponding backend services.

### Cache Consistency

The system uses a server-push invalidation mechanism. Both Catalog replicas send invalidation requests before modifying their local databases.

The Frontend provides two internal REST endpoints:

- POST /invalidate/{item_number}: Removes the affected cache entry and blocks lookups for that book.
- POST /invalidate/{item_number}/complete: Unblocks lookups after successful replica synchronization.

The cache also maintains per-book version numbers to prevent outdated responses from concurrent, in-flight lookup requests from being inserted into the cache after invalidation.

Caching can be enabled or disabled using the CACHE_ENABLED environment variable. When caching is disabled, every lookup is forwarded to a Catalog replica, while invalidation coordination remains active.

Both caching modes, round-robin load balancing, cache hits and misses, and LRU eviction were successfully tested.

## 5. Order Replication

The Order service uses a primary-backup replication model.

- Order Server 1 is the primary replica.
- Order Server 2 is the backup replica.
- Purchases received by Order Server 2 are forwarded to Order Server 1.
- The primary communicates with the Catalog primary to reserve the requested book quantity.
- After a successful purchase, the primary stores the order in its database.
- The primary then replicates the order to the backup replica.

Each Order replica maintains its own database.

### Idempotency

The system uses an Idempotency-Key for purchase requests.

This prevents duplicate processing when a client retries a request.

The same key ensures that a repeated request does not create another order or reduce the book quantity more than once.

## 6. Fault Tolerance and Recovery

The system handles temporary failures of the backup Order replica.

When Order Server 2 is unavailable:

- Order Server 1 can process and save the purchase.
- The system reports that replication is pending.
- The request can return HTTP 503 to indicate that replication has not completed.
- After Order Server 2 becomes available again, the client can retry using the same Idempotency-Key.
- The primary synchronizes the pending order with the backup.
- The retry does not create a duplicate order or reduce the catalog quantity again.

This behavior was tested by stopping the backup Order container, submitting a purchase, restarting the backup, and retrying the same request.

### Catalog Failure and Recovery

When the backup Catalog replica becomes unavailable during a write operation, the primary detects the replication failure and returns HTTP 503 (Service Unavailable).

The affected book is marked as unsynchronized, and its Frontend lookups remain blocked to prevent inconsistent or stale information from being returned.

After the backup becomes available again, the administrator can initiate manual recovery using:

POST /recover/{item_number}

The primary sends its current book information to the backup. After successful synchronization, the unsynchronized status is cleared, and the Frontend is notified to unblock lookups.

This mechanism was tested by stopping Catalog Server 2 and updating the price of Book 1 from 40 to 55. The primary returned a replication failure, and the Frontend rejected subsequent lookups.

After restarting the backup and executing the recovery request, both Catalog replicas and the Frontend returned the updated price of 55. The original price was restored after testing.

This design prioritizes consistency over availability for affected book lookups during replication failures. Recovery requires manual intervention, and automatic failover is not implemented.

## 7. Concurrent Purchase Handling

The system was tested with simultaneous purchase requests sent through the two Order replicas.

Both requests were processed successfully without overselling.

During the test, the available quantity changed from 7 to 5, and both orders were stored in both Order databases.

This confirms that the system handled concurrent purchases while maintaining order replication and stock consistency.

### Concurrent Catalog Write Handling

The Catalog primary uses a write lock to serialize concurrent write operations. Write requests received by the backup are forwarded to the primary, ensuring that all writes are coordinated by the same lock.

Book reservations also use atomic SQL operations that decrement the available quantity only when it is greater than zero.

To test concurrency control, the quantity of Book 2 was set to one. Two reservation requests were launched concurrently through different Catalog replicas.

The first reservation succeeded, while the second was rejected because the book was out of stock.

Both Catalog replicas and the Frontend subsequently returned a quantity of zero.

This test demonstrates that the system prevents overselling and maintains consistent stock information when competing reservation requests are submitted.

## 8. Docker Deployment

The system is deployed using Docker Compose.

It includes five services:

- Frontend
- Catalog Server 1
- Catalog Server 2
- Order Server 1
- Order Server 2

Separate Docker volumes are used for the databases of each replica to preserve data independently.

The services communicate using their Docker service names and internal ports.

### Running the System

From the project root directory, start all services using:

```bash
docker compose up -d --build
```

Check the service status using:

```bash
docker compose ps
```

The application can then be accessed through the Frontend at `http://localhost:5000`.

To stop the services, run:

```bash
docker compose down
```

## 9. Performance Evaluation

A performance test was conducted to compare Frontend response times with caching enabled and disabled.

The test used 30 iterations for each measurement.

### Experimental Results

| Metric | Average Response Time |
|---|---:|
| Cache Hit | 17.541 ms |
| Cache Miss | 25.445 ms |
| Cache Disabled | 26.794 ms |
| Cache Invalidation and Completion | 35.831 ms |

The results show that cache hits provide faster responses than cache misses and requests with caching disabled.

The average cache-hit response time was approximately 34.5% lower than the average response time with caching disabled.

The invalidation measurement represents the combined response time of the Frontend invalidation and invalidation-completion requests.

These measurements were collected in the local Docker environment and represent the tested configuration.

### Performance Comparison

![Performance Comparison](performance_comparison.png)


### Purchase Performance Evaluation

A separate experiment was conducted to measure the end-to-end response time of purchase operations.

The test performed 30 actual purchase requests for Book ID 5 through the Frontend. Each successful request was processed by the Order service, reserved the book quantity through the Catalog service, and replicated the order to the backup Order server.

### Purchase Performance With and Without Caching

An additional experiment was conducted to evaluate the effect of frontend caching on purchase response time. All five servers were running locally, and 30 purchase requests were issued for book ID 5 in each caching mode. The initial stock quantity was set to 30 before each experiment.

| Measurement | Caching Enabled | Caching Disabled |
|---|---:|---:|
| Successful purchases | 30/30 | 30/30 |
| Average response time | 2217.96 ms | 2200.77 ms |
| Median response time | 2205.03 ms | 2199.57 ms |
| Minimum response time | 2136.60 ms | 2119.01 ms |
| Maximum response time | 2370.11 ms | 2321.36 ms |

![Purchase Performance With and Without Caching](purchase_cache_comparison.png)

The results show that caching had little effect on purchase performance. The average response time was approximately 0.78% higher with caching enabled.

Unlike lookup operations, purchase operations cannot be served directly from the cache because they require stock updates, order creation, replication, and cache consistency coordination.

Therefore, frontend caching primarily improves read performance rather than write performance.

All 60 purchase requests completed successfully. After the experiments, the original stock quantity was restored, and both Catalog replicas returned identical book information.

The detailed measurement results are available in:

- `purchase_performance_on.csv`
- `purchase_performance_off.csv`
- `purchase_cache_comparison.png`

### Purchase Experimental Results

| Metric | Result |
|---|---:|
| Total Iterations | 30 |
| Successful Purchases | 30 |
| Failed Purchases | 0 |
| Average Response Time | 114.81 ms |
| Median Response Time | 95.45 ms |
| Minimum Response Time | 66.31 ms |
| Maximum Response Time | 427.23 ms |

All 30 purchase requests completed successfully with HTTP 200 responses.

The results were collected in the local Docker environment. The measured response time represents the complete purchase request from the Frontend until the response was received.

The original book quantity was restored after the experiment, and synchronization between both Catalog replicas was verified.

The detailed measurements are available in `purchase_performance_results.csv`.

### Purchase Performance Comparison

![Purchase Performance Comparison](purchase_performance_comparison.png)

### Cache Consistency Test

A real catalog update was performed to verify cache consistency. Book 1 was first requested through the Frontend to populate the cache. Its original price was 40. The price was then updated to 41 through the primary Catalog server. After the update, the Frontend returned fresh data, and both Catalog replicas remained synchronized. The original price was restored to 40, while the quantity remained 3.

| Test Stage | Frontend | Catalog 1 | Catalog 2 |
|---|---:|---:|---:|
| Before update | 40 | 40 | 40 |
| After update | 41 | 41 | 41 |
| After restoring original price | 40 | 40 | 40 |

A further performance test measured the complete catalog update process and the first Frontend read after each update. The test was repeated 30 times using alternating prices to ensure actual updates and cache invalidation.

| Metric | Average (ms) | Median (ms) |
|---|---:|---:|
| Full Catalog Update and Cache Invalidation | 71.57 | 64.38 |
| First Read After Update (Cache Miss) | 25.07 | 25.54 |

All 30 iterations succeeded. The updated price was correctly returned by the Frontend and the second Catalog replica in every iteration. The original price and quantity were restored and verified after testing.

![Cache Consistency Performance](cache_consistency_comparison.png)

The results confirm that cache invalidation and replica synchronization work correctly after catalog updates. The measurements were collected in the local Docker environment.

## 10. Design Trade-offs and Future Improvements

### Design Trade-offs

The primary-backup replication model simplifies write coordination and helps maintain consistency, but it makes the primary server a potential bottleneck and does not provide automatic failover.

Synchronous replication improves consistency by waiting for the backup acknowledgment, but it increases response time and makes successful operations dependent on backup availability.

The in-memory Frontend cache improves read performance, but cached data is lost when the Frontend restarts.

The write lock prevents conflicting Catalog updates but limits write parallelism because write operations are serialized.

The limited cache capacity reduces memory consumption, while the LRU policy retains recently accessed books. However, frequent access to more books than the cache capacity may cause repeated cache misses and evictions.

Server-push invalidation improves cache consistency but introduces additional REST communication overhead during write operations.

Blocking affected lookups during replication failures prevents stale information from being returned but temporarily reduces availability.

The Catalog recovery mechanism relies on in-memory tracking of unsynchronized books and does not provide durable recovery tracking across primary server restarts.

### Possible Improvements

Future extensions could include automatic primary failover, persistent retry queues for failed replication, stronger monitoring, and authentication for internal service communication. Additional stress testing under heavier workloads could also provide a better evaluation of system performance.

Additional future improvements include:

- Automatic Catalog replica recovery and synchronization.
- Persistent tracking of incomplete replication operations.
- Configurable cache capacity based on workload requirements.
- Avoiding unnecessary cache invalidation and replication when an update does not change existing values.
- Idempotent Catalog reservation and release operations to prevent duplicate stock modifications during retries.
- More extensive concurrency, failure recovery, and scalability testing.


## 11. Conclusion

Bazar.com demonstrates the use of distributed services, primary-backup replication, caching, load balancing, and fault-tolerance mechanisms.

The implementation supports replicated Catalog and Order services, protects against duplicate purchase processing, handles concurrent purchases, and recovers from temporary backup failures.

The performance evaluation also demonstrates the benefit of caching for frequently requested book information.

