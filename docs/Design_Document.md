# Bazar.com - System Design Document

## 1. Introduction

Bazar.com is a simple online bookstore developed for the Distributed and Operating Systems course. The project demonstrates how a system can be divided into multiple independent services that communicate over a network.

Users can search for books by topic, view book information, and purchase available books. The system consists of three main services: Frontend, Catalog, and Order. Each service has a specific responsibility, and they communicate using HTTP REST APIs and JSON.

We used Python and Flask to develop the services, SQLite for data storage, and Docker Compose to run the services in separate containers.

### 1.1 Project Objectives

The main objectives of this project are:

- Allow users to search for books by topic.
- Display book information, including price and available quantity.
- Allow users to purchase books that are in stock.
- Update the available quantity after a successful purchase.
- Store book information and order records persistently.
- Run each service in a separate Docker container.
- Demonstrate communication and coordination between distributed services.

## 2. System Architecture

Bazar.com follows a microservices architecture consisting of three services. Each service handles a separate part of the bookstore functionality. This separation makes the system easier to organize, maintain, and extend.

### 2.1 Frontend Service

The Frontend Service acts as the main entry point for the client. It receives user requests and forwards them to the appropriate service.

It provides three main operations:

- Search for books by topic.
- Retrieve information about a specific book.
- Forward purchase requests to the Order Service.

The Frontend does not manage book data or store orders. Its main responsibility is handling client requests and communicating with the other services.

### 2.2 Catalog Service

The Catalog Service manages the bookstore's book information. It stores each book's ID, title, topic, price, and available quantity in an SQLite database.

Its responsibilities include searching for books, retrieving book information, updating prices and quantities, and reserving or releasing book copies.

When a purchase is requested, the Catalog Service checks and updates the available stock.

### 2.3 Order Service

The Order Service handles the purchase process. When it receives a purchase request, it communicates with the Catalog Service to retrieve book information and check availability.

If the book is available, the Order Service requests a stock reservation from the Catalog Service. After the reservation succeeds, it records the order in its own SQLite database.

If saving the order fails, the service attempts to release the reserved copy to restore the stock.

## 3. Communication and APIs

The services communicate through HTTP REST APIs, using JSON for request and response data.

The client runs on the host machine and sends requests to the Frontend Service. The Frontend then forwards each request to either the Catalog Service or the Order Service.

### 3.1 Available API Endpoints

| Service | Method | Endpoint | Description |
|---|---|---|---|
| Frontend | GET | `/search/<topic>` | Search for books |
| Frontend | GET | `/info/<id>` | Retrieve book information |
| Frontend | POST | `/purchase/<id>` | Request a book purchase |
| Catalog | GET | `/search/<topic>` | Return matching books |
| Catalog | GET | `/info/<id>` | Return book information |
| Catalog | PUT | `/update/<id>` | Update book price or quantity |
| Catalog | POST | `/reserve/<id>` | Reserve one book copy |
| Catalog | POST | `/release/<id>` | Release a reserved copy |
| Order | POST | `/purchase/<id>` | Process a purchase |

### 3.2 Purchase Process

The purchase process involves communication between all three services:

1. The client sends a purchase request to the Frontend Service.
2. The Frontend forwards the request to the Order Service.
3. The Order Service requests the book information from the Catalog Service.
4. The Order Service checks whether the book is available.
5. If the book is available, the Order Service requests the reservation of one copy.
6. The Catalog Service decreases the quantity only if at least one copy is available.
7. After a successful reservation, the Order Service saves the purchase in its database.
8. The system returns a success or failure message to the client.

If the book is unavailable, the purchase is rejected. If saving the order fails after reserving the book, the Order Service attempts to restore the reserved quantity.

## 4. Data Persistence

We used SQLite because it is lightweight and does not require a separate database server.

The project uses two separate databases:

- **Catalog Database:** Stores book IDs, titles, topics, prices, and available quantities.
- **Order Database:** Stores completed order records, including the book ID, title, price, and order date.

Keeping separate databases allows each service to manage its own data.

We also used Docker named volumes to preserve database files when containers are stopped or removed. This allows the stored information to remain available when the services are started again.

## 5. Docker Deployment

Docker is used to run each service in a separate Linux container. Docker Compose manages the containers and their communication.

The services use the following ports:

- Catalog Service: `5001`
- Order Service: `5002`
- Frontend Service: `5000`

The services communicate using their Docker Compose service names. For example, the Order Service connects to the Catalog Service through `http://catalog:5001`.

The client runs directly on the host machine and sends requests to the Frontend Service through `http://localhost:5000`.

To build and start the services, we use:

`docker compose up --build`

The client is started separately using:

`python client/client.py`

## 6. Testing and Results

We tested the main functions of the system to verify that the services communicate correctly and that book and order data are handled as expected.

The tests included:

- **Book Search:** Searching for books using a topic and displaying the matching results.
- **Book Information:** Retrieving a book's title, price, and available quantity.
- **Book Update:** Updating the price and quantity through the Catalog Service.
- **Successful Purchase:** Purchasing an available book and displaying the confirmation message, such as `bought book RPCs for Noobs`.
- **Out-of-Stock Purchase:** Setting the available quantity to zero and verifying that the purchase is rejected.
- **Data Persistence:** Restarting the Docker services and checking that catalog and order records remain stored.
- **Concurrent Purchase Test:** Setting the quantity of a book to one and sending two purchase requests at nearly the same time. One request succeeded, while the other was rejected. The final quantity was zero, and only one new order was recorded.

These tests demonstrated that the main bookstore operations work correctly, including handling two simultaneous purchase requests for the last available copy.

## 7. Design Decisions and Limitations

### 7.1 Design Decisions and Trade-offs

We chose a microservices architecture instead of building the system as one application. This separates responsibilities and allows each service to be developed and maintained independently. However, it also requires communication between services, which introduces network-related failures.

We chose Flask because it is lightweight and provides a simple way to implement REST APIs. SQLite was selected because it is easy to configure and suitable for a small course project. However, SQLite is not intended to handle large-scale production workloads.

We also used separate databases for Catalog and Order so that each service manages its own data. The trade-off is that a purchase involves more than one service and database, so the system needs to handle cases where one operation succeeds and another fails.

### 7.2 Limitations and Known Failure Cases

The current version has some limitations:

- It does not include user accounts or login functionality.
- It does not provide an online payment system.
- Book search requires an exact topic match, ignoring letter case.
- If the Catalog Service is unavailable, book information and purchase operations cannot be completed.
- If saving an order fails, the system attempts to release the reserved copy. However, if the release request also fails, the stock may remain reserved.
- The project uses SQLite and a simple deployment setup intended for course requirements rather than production use.

### 7.3 Future Improvements

Possible future improvements include:

- Adding user registration and login.
- Integrating an online payment system.
- Supporting more advanced book searching and filtering.
- Improving the user interface.
- Adding more detailed order history and management.
- Improving failure recovery and transaction handling between services.

## 8. How to Run the Project

Follow these steps to run Bazar.com:

1. Install Docker Desktop and make sure it is running.
2. Install Python on the host machine.
3. Open a terminal in the project root directory.
4. Install the client dependency:

   `pip install requests`

5. Build and start the services:

   `docker compose up --build`

6. Open another terminal in the project root directory.
7. Run the client:

   `python client/client.py`

8. Use the client menu to search for books, view book information, and purchase books.

To stop the services, run:

`docker compose down`

The Catalog and Order databases are stored in Docker named volumes, so their data remains available after stopping the services. Avoid using `docker compose down -v` if you want to preserve the stored data.

## 9. Conclusion

Bazar.com demonstrates how an online bookstore can be implemented using independent microservices. The Frontend, Catalog, and Order services communicate through REST APIs, while SQLite provides persistent data storage. Docker Compose makes it easier to build and run the services together. The project also demonstrates important concepts such as service communication, inventory management, and handling concurrent purchase requests.
