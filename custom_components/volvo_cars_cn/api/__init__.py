"""API layer for the Volvo Cars China backend.

Independent of Home Assistant so it can be unit tested on its own:

- auth: account login, token refresh, API gateway signing;
- client: grpc.aio channels, bearer token and VIN metadata;
- services: hosts and gRPC method table;
- streams: state subscriptions with the reopen rules;
- commands: remote commands that wait for the final status;
- rest: the vehicle services that answer JSON over HTTPS;
- capabilities: what each car can do, from the app's capability table;
- trips: the driving journal;
- coordinates: GCJ-02 to WGS-84.
"""
