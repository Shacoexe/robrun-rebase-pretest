/* Rebased by tools/rebase_offsets.py; Steam build 27598886.
 * GameAssembly SHA-256: ba1f6c3e1ce673a6339699d5db6721707b1417937dc07992e5f889a75f784e22
 * Rebase date: 2026-12-23 */

#ifndef RR_NATIVE_OFFSETS_H
#define RR_NATIVE_OFFSETS_H
/* REBASE (rounds 10-13, verified in rebase/_verify_out.txt):
 * MOVE_CLASS_REF is a CODE RVA (consumer reads 7 bytes, expects 48 8B 0D and
 * follows the RIP-relative displacement); REPLICATION_CLASS and the SF cells
 * are DATA cells (consumer reads the qword); INVENTORY_SLOT_GET is the
 * armor_static() code window whose first 160 bytes must contain a
 * RIP-relative load of the InventorySlotDescription cell; NULL_COST is the
 * null-return method (body 33 C0 C3) compared against a Func`1 method ptr. */
#define RR_NATIVE_MOVE_CLASS_REF 0x937450u /* code: 48 8B 0D disp=0x6BA6281 -> MoveItemAction cell 0x74DD6D8 */
#define RR_NATIVE_REPLICATION_CLASS 0x74BD9B8u /* data cell: Models.Replication.ReplicationUtil_TypeInfo */
#define RR_NATIVE_INVENTORY_SLOT_GET 0x3C7B930u /* armor_static window: ISD cell 0x7456698 loaded at site +0x12 */
#define RR_NATIVE_NULL_COST 0x741930u /* null-return method, body 33 C0 C3 (verified) */
#endif
