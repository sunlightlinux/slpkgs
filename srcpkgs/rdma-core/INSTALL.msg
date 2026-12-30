The service that loads the RDMA kernel modules is not started at boot by
itself. On a machine with InfiniBand, RoCE or iWARP hardware, enable it:

  # slinitctl enable rdma
