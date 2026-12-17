# Operational boundaries

Run on a trusted, patched single-user demonstration workstation. Bind loopback only. Do not expose the application, model server or replay broker on a public interface. Use a trusted SSH tunnel for a remote client. Anyone who learns a complete role URL has that role. The presenter can control rooms and see temporary transcripts. An audience member can still view shared footage. Keep links, service logs, images and test artifacts private.

Stop the service before changing its files. To invalidate existing presenter and audience links, stop the service, remove only the corresponding local role files from the private state directory, and start again. Share newly generated links only with authorized people. Never add private videos to the numbered package fixtures or edit the release checksums to include them.

The default runtime applies a process-local network guard to the dashboard and uses loopback. This guard is not a firewall. Configuring custom RTSP sources changes network access. Only configure trusted cameras. Review and limit local disk retention of imports, queue metadata, diagnostic exports and benchmark results. The application has no remote paging or emergency delivery guarantee. Stop a demo if the system indicates a stale input, unavailable inbox, missing audio or disconnected client. Arrange independent human review.

For a security report, contact the repository owner privately. Never include real footage, health information, login links or local keys in public issues.
