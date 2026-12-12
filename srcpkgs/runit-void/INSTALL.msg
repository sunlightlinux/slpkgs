Sunlight Linux: slinit is the default init, optimized for this
system; runit-void was installed as an optional alternative and the
init was NOT changed. /usr/bin/init and halt, poweroff, reboot and
shutdown stay slinit's (the "init" group of xbps-alternatives). To boot
with runit, on purpose:  xbps-alternatives -s runit-void -g init
Back to slinit:          xbps-alternatives -s slinit-services -g init
After a switch, reboot and halt are already the other init's: restart
with the init that runs, slinit-shutdown -r under slinit, runit-init 6
under runit.

The default cgroup mode has changed from "hybrid" to "unified". Users
should update CGROUP_MODE to "unified" (recommended) or "hybrid" in
rc.conf.

Note that some container runtimes and images may not work optimally or
at all with the "hybrid" cgroup mode due to ongoing deprecation of
cgroup1 support.
