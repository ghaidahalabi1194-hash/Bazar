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

The Catalog service uses a primary-backup replication model.

- Catalog Server 1 acts as the primary replica.
- Catalog Server 2 acts as the backup replica.
- Write operations are handled by the primary replica.
- The primary invalidates the relevant Frontend cache entry before updating catalog data.
- After the update, the primary replicates the change to the backup.
- Once replication is completed, the Frontend cache invalidation process is completed.
- If the backup receives a write request, it forwards the request to the primary.

This design keeps the catalog replicas synchronized and helps prevent stale cached information from being returned.

## 4. Frontend Caching and Load Balancing

The Frontend communicates with the available Catalog and Order replicas.

It uses round-robin selection to distribute requests between the configured replicas.

The Frontend also implements an LRU cache for read operations.

- Frequently accessed book information can be served from the cache.
- Cache entries are invalidated when catalog data changes.
- The cache uses invalidation protection to prevent stale data from being returned during updates.
- Caching is applied to read operations, not purchase operations.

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

## 7. Concurrent Purchase Handling

The system was tested with simultaneous purchase requests sent through the two Order replicas.

Both requests were processed successfully without overselling.

During the test, the available quantity changed from 7 to 5, and both orders were stored in both Order databases.

This confirms that the system handled concurrent purchases while maintaining order replication and stock consistency.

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

### Possible Improvements

Future extensions could include automatic primary failover, persistent retry queues for failed replication, stronger monitoring, and authentication for internal service communication. Additional stress testing under heavier workloads could also provide a better evaluation of system performance.


## 11. Conclusion

Bazar.com demonstrates the use of distributed services, primary-backup replication, caching, load balancing, and fault-tolerance mechanisms.

The implementation supports replicated Catalog and Order services, protects against duplicate purchase processing, handles concurrent purchases, and recovers from temporary backup failures.

The performance evaluation also demonstrates the benefit of caching for frequently requested book information.

