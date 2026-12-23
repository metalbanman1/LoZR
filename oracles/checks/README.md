# Oracles checks

Every item source in Oracle of Seasons and Oracle of Ages, from the disassembly
(Stewmath's oracles-disasm). Each row has a file:line reference; those were taken from an earlier
combined tree and still need checking against the lozr branch.
`ng_slot` is the matching slot in oracles-randomizer-ng, if it has one.

Decisions:
- The combined game is always linked: linked-only checks are normal checks, and the unlinked
  versions of checks that change when linked go away.
- Gasha nuts: the first 16 nuts harvested, in any spot, are checks (spots can be planted again); later nuts
  stay random.
- Shops: an optional setting shuffles the items in shops, with random rupee prices fixed per seed.
- Seed trees: seed types are shuffled, as in ng.

To confirm in game: the Maku Path torch key (Ages 0x0409), unused chest entries (Ages 0x0051,
second 0x05c0, 0x00d4), inferred groups of rooms that share object data, and the linked Vire
reward (treasure $4d, the scent seedling, instead of the pyramid jewel) in the earlier tree.
