Nothing is scheduled until you ask for it. The periods and mount points
are in /etc/default/btrfsmaintenance; after editing it run

	/usr/share/btrfsmaintenance/btrfsmaintenance-refresh-cron.sh

which links the scripts into /etc/cron.{daily,weekly,monthly}. That needs
a cron daemon that runs those directories (cronie). The systemd timers of
the upstream package are not installed.
