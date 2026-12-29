AGENT_ROOT := $(abspath $(CURDIR)/..)

.PHONY: wksplist txt FORCE

wksplist: FORCE
	@$(MAKE) --no-print-directory -C "$(AGENT_ROOT)" wksplist

txt: ../tmp/workspace.txt
../tmp/workspace.txt: FORCE
	@$(MAKE) --no-print-directory -C "$(AGENT_ROOT)" wksp

FORCE:
