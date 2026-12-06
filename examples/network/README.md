# Three-component parcel relay

The source sends two identical resources, the relay forwards them, and the
sink stores them. The network has no world or brain component. Its channels
are source -> relay -> sink. Each component uses its own document and
parallel local selection policy, with one wave per superstep.

From the repository root:

    python -m examples.network

The source's outgoing messages become visible to the relay after the first
barrier at which they are sent. The sink cannot receive those same messages
until a later barrier. Identical messages retain their multiplicity.

The parallel scheduler selects each distinct grounded rule instance at most
once per local wave. Accordingly, the two identical parcels leave the source
in successive supersteps. The relay's Horn relation is a set-valued view of
its inbox, not an additional parcel. After four supersteps the sink contains
both resources. The example uses no game-specific routing code.
