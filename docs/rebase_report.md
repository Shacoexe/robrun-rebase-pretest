# Rebase report — Rob Run offsets

- **Data:** Steam build 27598886 (old 26866884), rebase date 2026-12-23
- **GameAssembly SHA-256:** `ba1f6c3e1ce673a6339699d5db6721707b1417937dc07992e5f889a75f784e22`
- **dump.cs SHA-256:** `8d740ac69c09cdbf43b43c72a288f50466bded28c06b7cd281ee2ef75589f0c4`
- **Tool:** `tools/rebase_offsets.py` (Il2CppDumper Kyouzo fork, metadata v39)

## Counters

| Header | defines | changed | unchanged | not found |
|---|---|---|---|---|
| robrun_offsets.h | 49 | 0 | 49 | 0 |
| robrun_sdk_offsets.h | 173 | 0 | 169 | 0 |
| rr_native_offsets.h | 4 | recovered: 4 |

## Valori finali RR_SF_* / RR_NATIVE_* (rounds 10-13, verificati)

Celle/celli risolti via types[] (voci Il2CppType da 16 byte; per CLASS/VALUETYPE il datapoint È l'indice typeDefinitions con stride 82) e confermati contro script.json ScriptMetadata; verifica in-file in `rebase/_verify_out.txt`.

| Define | Valore | Natura | Evidenza |
|---|---|---|---|
| RR_NATIVE_INVENTORY_SLOT_GET | 0x3C7B930 | nativo | finestra armor_static 160B: cella ISD 0x7456698 caricata al sito +0x12 |
| RR_NATIVE_MOVE_CLASS_REF | 0x937450 | nativo | code 48 8B 0D disp=0x6BA6281 -> cella MoveItemAction 0x74DD6D8 |
| RR_NATIVE_NULL_COST | 0x741930 | nativo | metodo null-return, corpo 33 C0 C3 |
| RR_NATIVE_REPLICATION_CLASS | 0x74BD9B8 | nativo | data cell Models.Replication.ReplicationUtil_TypeInfo |
| RR_SF_BATTLECAMERAMODEL | 0x7458440 | data cell | Game.Battle.Entities.Player.Camera.BattleCameraModel_TypeInfo |
| RR_SF_BATTLECHARACTERMODEL | 0x745BBF0 | data cell | Models.Models.BattleCharacter.BattleCharacterModel_TypeInfo |
| RR_SF_GAMEMODELS | 0x74B8118 | data cell | Models.Models.GameModels_TypeInfo |
| RR_SF_INVENTORYSLOT | 0x7456240 | data cell | Models.Models.InventorySlot.InventorySlot_TypeInfo |
| RR_SF_USEENTITYCOMMANDDESCRIPTION | 0x74A22E8 | data cell | Models.References.Input.UseEntityCommandDescription_TypeInfo |
| RR_SF_WORLDENTITIESMODEL | 0x74DAAE8 | data cell | Models.Models.WorldEntities.WorldEntitiesModel_TypeInfo |
| RR_SF_WORLDMODEL | 0x8206828 | data cell | nessuna cella nel nuovo binario (probe 4: 0/2 slot types[] con token); zero consumer nel repo |

## robrun_offsets.h — RR_OFF_*

| Define | Vecchio | Nuovo | Stato |
|---|---|---|---|
| RR_OFF_WORLD_ENTITIES | 0x38 | 0x38 | unchanged |
| RR_OFF_WEM_BATTLE_CHARS | 0x18 | 0x18 | unchanged |
| RR_OFF_WEM_VEHICLES | 0x58 | 0x58 | unchanged |
| RR_OFF_CHAR_ID | 0x38 | 0x38 | unchanged |
| RR_OFF_CHAR_DATA | 0x40 | 0x40 | unchanged |
| RR_OFF_CHAR_CONFIG | 0x48 | 0x48 | unchanged |
| RR_OFF_CHAR_TRANSFORM | 0x58 | 0x58 | unchanged |
| RR_OFF_CHAR_REPL_TRANSFORM | 0x60 | 0x60 | unchanged |
| RR_OFF_CHAR_ISDEAD | 0xF0 | 0xF0 | unchanged |
| RR_OFF_CHAR_PRIVATE | 0x10 | 0x10 | unchanged |
| RR_OFF_CTM_X | 0x10 | 0x10 | unchanged |
| RR_OFF_CTM_Y | 0x14 | 0x14 | unchanged |
| RR_OFF_CTM_Z | 0x18 | 0x18 | unchanged |
| RR_OFF_CTM_PITCH | 0x1C | 0x1C | unchanged |
| RR_OFF_CTM_YAW | 0x20 | 0x20 | unchanged |
| RR_OFF_CTM_ROLL | 0x24 | 0x24 | unchanged |
| RR_OFF_TRANSFORM_X | 0x10 | 0x10 | unchanged |
| RR_OFF_TRANSFORM_Y | 0x18 | 0x18 | unchanged |
| RR_OFF_TRANSFORM_Z | 0x20 | 0x20 | unchanged |
| RR_OFF_TRANSFORM_RX | 0x28 | 0x28 | unchanged |
| RR_OFF_TRANSFORM_RY | 0x30 | 0x30 | unchanged |
| RR_OFF_TRANSFORM_RZ | 0x38 | 0x38 | unchanged |
| RR_OFF_RTRANSFORM_POS | 0x10 | 0x10 | unchanged |
| RR_OFF_RTRANSFORM_RX | 0x18 | 0x18 | unchanged |
| RR_OFF_RTRANSFORM_RY | 0x20 | 0x20 | unchanged |
| RR_OFF_RTRANSFORM_RZ | 0x28 | 0x28 | unchanged |
| RR_OFF_DATA_COMMON | 0x20 | 0x20 | unchanged |
| RR_OFF_DATA_PRIVATE | 0x28 | 0x28 | unchanged |
| RR_OFF_DATA_PUBLIC | 0x30 | 0x30 | unchanged |
| RR_OFF_COMMON_ROLE | 0x20 | 0x20 | unchanged |
| RR_OFF_PRIVATE_HEALTH | 0x38 | 0x38 | unchanged |
| RR_OFF_PUBLIC_ARMOR | 0x38 | 0x38 | unchanged |
| RR_OFF_CHAR_WEAPON | 0x150 | 0x150 | unchanged |
| RR_OFF_CHAR_CROUCH | 0x160 | 0x160 | unchanged |
| RR_OFF_CHAR_STANCE | 0x1F8 | 0x1F8 | unchanged |
| RR_OFF_CHAR_PBM | 0x260 | 0x260 | unchanged |
| RR_OFF_WEAPON_ITEM | 0x10 | 0x10 | unchanged |
| RR_OFF_CROUCH_BOOL | 0x10 | 0x10 | unchanged |
| RR_OFF_STANCE_REF | 0x18 | 0x18 | unchanged |
| RR_OFF_PBM_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_CAM_POS | 0x10 | 0x10 | unchanged |
| RR_OFF_CAM_ROT | 0x1C | 0x1C | unchanged |
| RR_OFF_CAM_FWD | 0x3C | 0x3C | unchanged |
| RR_OFF_CAM_RIGHT | 0x48 | 0x48 | unchanged |
| RR_OFF_CAM_UP | 0x54 | 0x54 | unchanged |
| RR_OFF_CAM_DIST | 0x60 | 0x60 | unchanged |
| RR_OFF_HEALTH_VALUE | 0x10 | 0x10 | unchanged |
| RR_OFF_HEALTH_DEAD | 0x18 | 0x18 | unchanged |
| RR_OFF_HEALTH_MAX | 0x20 | 0x20 | unchanged |

## robrun_sdk_offsets.h — RR_OFF_*

| Define | Vecchio | Nuovo | Stato |
|---|---|---|---|
| RR_OFF_FC_OWNER_MODEL | 0xE0 | 0xE0 | unchanged |
| RR_OFF_FC_OWNER_INPUT | 0x38 | 0x38 | unchanged |
| RR_OFF_FC_OWNER_AIM | 0x1C0 | 0x1C0 | unchanged |
| RR_OFF_FC_TARGET_UPDATER | 0x70 | 0x70 | unchanged |
| RR_OFF_FC_VEH_TARGET_UPDATER | 0x78 | 0x78 | unchanged |
| RR_OFF_FC_TARGET_FILTERS | 0x10 | 0x10 | unchanged |
| RR_OFF_FC_TARGET_MODEL | 0x18 | 0x18 | unchanged |
| RR_OFF_FC_BATTLE_TARGET | 0x1A0 | 0x1A0 | unchanged |
| RR_OFF_FC_BATTLE_VEH_TARGET | 0x1A8 | 0x1A8 | unchanged |
| RR_OFF_FC_FILTER_SUBSYSTEMS | 0x28 | 0x28 | unchanged |
| RR_OFF_FC_GAME_MIX_STATE | 0xB8 | 0xB8 | unchanged |
| RR_OFF_FC_BRAIN_ACTIVE | 0xA0 | 0xA0 | kept-old: mActiveCameraPreviousFrame rimosso da CinemachineBrain; il consumer freecam degrada tramite i check u_is() |
| RR_OFF_FC_BRAIN_FRAME | 0x70 | 0x70 | unchanged |
| RR_OFF_CAMERA_BRAIN_STATE | 0x90 | 0x90 | unchanged |
| RR_OFF_AIM_GAME_GLOBAL | 0x30 | 0x30 | unchanged |
| RR_OFF_AIM_GLOBAL_SENSITIVITY | 0x58 | 0x58 | unchanged |
| RR_OFF_AIM_WEAPON_SENSITIVITY | 0x18 | 0x18 | unchanged |
| RR_OFF_BATTLE_NETWORK | 0x218 | 0x218 | unchanged |
| RR_OFF_NETWORK_PACKET | 0x10 | 0x10 | unchanged |
| RR_OFF_NETWORK_INPUT | 0x14 | 0x14 | unchanged |
| RR_OFF_NETWORK_PING | 0x18 | 0x18 | unchanged |
| RR_OFF_NETWORK_CONNECTED | 0x20 | 0x20 | unchanged |
| RR_OFF_FC_VCAM_STATE | 0x130 | 0x130 | unchanged |
| RR_OFF_FC_MIX_STATE | 0x228 | 0x228 | unchanged |
| RR_OFF_FC_BLEND_STATE | 0xE0 | 0xE0 | kept-old: CinemachineBlendListCamera assente dal dump nuovo; nessun consumer del define |
| RR_OFF_AL_PROLONGED | 0x348 | 0x348 | unchanged |
| RR_OFF_AL_PROCESS | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_PROCESS_ID | 0x10 | 0x10 | unchanged |
| RR_OFF_AL_PRIVATE_DATA | 0x28 | 0x28 | unchanged |
| RR_OFF_AL_INV_ITEMS | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_INVENTORY | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_INV_DESC | 0x28 | 0x28 | unchanged |
| RR_OFF_AL_INV_WIDTH | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_INV_HEIGHT | 0x24 | 0x24 | unchanged |
| RR_OFF_AL_ITEM_SIZE | 0x24 | 0x24 | unchanged |
| RR_OFF_AL_ITEM_STACK | 0x2C | 0x2C | unchanged |
| RR_OFF_AL_ITEM_STACKABLE | 0x34 | 0x34 | unchanged |
| RR_OFF_AL_ITEM_RARITY | 0x30 | 0x30 | unchanged |
| RR_OFF_AL_REFERENCES_ITEMS | 0x670 | 0x670 | unchanged |
| RR_OFF_AL_STATIC_LOOT | 0x98 | 0x98 | unchanged |
| RR_OFF_AL_RANDOM_LOOT | 0xA0 | 0xA0 | unchanged |
| RR_OFF_AL_NODES | 0xB0 | 0xB0 | unchanged |
| RR_OFF_AL_TAKEN | 0x10 | 0x10 | unchanged |
| RR_OFF_AL_STATIC_DESC | 0x18 | 0x18 | unchanged |
| RR_OFF_AL_RANDOM_DESC | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_RANDOM_ITEM | 0x18 | 0x18 | unchanged |
| RR_OFF_AL_STATIC_ITEM | 0x28 | 0x28 | unchanged |
| RR_OFF_AL_STATIC_POS | 0x30 | 0x30 | unchanged |
| RR_OFF_AL_STATIC_POINT | 0x4C | 0x4C | unchanged |
| RR_OFF_AL_RANDOM_POS | 0x24 | 0x24 | unchanged |
| RR_OFF_AL_RANDOM_POINT | 0x40 | 0x40 | unchanged |
| RR_OFF_AL_LOOT_ITEM | 0x20 | 0x20 | unchanged |
| RR_OFF_AL_LOOT_COUNT | 0x28 | 0x28 | unchanged |
| RR_OFF_AL_LOOT_TIME | 0x30 | 0x30 | unchanged |
| RR_OFF_AL_LOOT_COST | 0x40 | 0x40 | unchanged |
| RR_OFF_WEM_SECURITY_PANELS | 0xB8 | 0xB8 | unchanged |
| RR_OFF_ALARM_PANEL_DESC | 0x18 | 0x18 | unchanged |
| RR_OFF_ALARM_PANEL_HACKED | 0x10 | 0x10 | unchanged |
| RR_OFF_ALARM_DESC_ID | 0x20 | 0x20 | unchanged |
| RR_OFF_ALARM_DESC_POS | 0x30 | 0x30 | unchanged |
| RR_OFF_WEM_BUILDINGS | 0x190 | 0x190 | unchanged |
| RR_OFF_BUILDING_ID | 0x38 | 0x38 | unchanged |
| RR_OFF_BUILDING_CAMERAS | 0x70 | 0x70 | unchanged |
| RR_OFF_SECURITY_CAMERA_LIST | 0x18 | 0x18 | unchanged |
| RR_OFF_SECURITY_CAMERA_DESC | 0x28 | 0x28 | unchanged |
| RR_OFF_SECURITY_CAMERA_BROKEN | 0x10 | 0x10 | unchanged |
| RR_OFF_CAMERA_DESC_ID | 0x20 | 0x20 | unchanged |
| RR_OFF_CAMERA_DESC_POS | 0x30 | 0x30 | unchanged |
| RR_OFF_CAMERA_DESC_ROT | 0x3C | 0x3C | unchanged |
| RR_OFF_CAMERA_DESC_ZONES | 0x50 | 0x50 | unchanged |
| RR_OFF_WEM_CONTAINERS | 0x20 | 0x20 | unchanged |
| RR_OFF_WEM_DROPPED_LOOT | 0x38 | 0x38 | unchanged |
| RR_OFF_WEM_VEHICLE_LOOT | 0x40 | 0x40 | unchanged |
| RR_OFF_WEM_DOORS | 0x48 | 0x48 | unchanged |
| RR_OFF_WEM_CARS | 0x60 | 0x60 | unchanged |
| RR_OFF_WEM_HELICOPTERS | 0x68 | 0x68 | unchanged |
| RR_OFF_WEM_HIDE_OBJECTS | 0x1B0 | 0x1B0 | unchanged |
| RR_OFF_CONTAINER_POS | 0x28 | 0x28 | unchanged |
| RR_OFF_DOOR_STATE | 0x30 | 0x30 | unchanged |
| RR_OFF_DOOR_POS | 0x38 | 0x38 | unchanged |
| RR_OFF_DOOR_STATE_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_DROPPED_LOOT_POS | 0x28 | 0x28 | unchanged |
| RR_OFF_VEHICLE_LOOT_POS | 0x28 | 0x28 | unchanged |
| RR_OFF_POS_X | 0x10 | 0x10 | unchanged |
| RR_OFF_POS_Y | 0x14 | 0x14 | unchanged |
| RR_OFF_POS_Z | 0x18 | 0x18 | unchanged |
| RR_OFF_INTERACT_POS_X | 0x10 | 0x10 | unchanged |
| RR_OFF_INTERACT_POS_Y | 0x14 | 0x14 | unchanged |
| RR_OFF_INTERACT_POS_Z | 0x18 | 0x18 | unchanged |
| RR_OFF_LOOK_MODEL | 0x70 | 0x70 | unchanged |
| RR_OFF_CHAR_SKELETON | 0x138 | 0x138 | unchanged |
| RR_OFF_CHAR_INVEH | 0x1D0 | 0x1D0 | unchanged |
| RR_OFF_CHAR_STATE | 0x1E8 | 0x1E8 | unchanged |
| RR_OFF_CHAR_KNOCKOUT | 0x2A0 | 0x2A0 | unchanged |
| RR_OFF_COMMON_ITEM_IN_HANDS | 0xB8 | 0xB8 | unchanged |
| RR_OFF_INVEH_ID | 0x10 | 0x10 | unchanged |
| RR_OFF_INVEH_TYPE | 0x20 | 0x20 | unchanged |
| RR_OFF_STATE_HIDDEN | 0x20 | 0x20 | unchanged |
| RR_OFF_HIDDEN_ID_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_HIDE_DESC | 0x18 | 0x18 | unchanged |
| RR_OFF_HIDE_DESC_ID | 0x20 | 0x20 | unchanged |
| RR_OFF_HIDE_DESC_POS | 0x30 | 0x30 | unchanged |
| RR_OFF_HIDE_DESC_TYPE | 0x28 | 0x28 | unchanged |
| RR_OFF_HIDE_OCCUPANT | 0x10 | 0x10 | unchanged |
| RR_OFF_HIDE_DESC_ROT | 0x3C | 0x3C | unchanged |
| RR_OFF_HIDE_DESC_INTERACT | 0x4C | 0x4C | unchanged |
| RR_OFF_BATTLE_VOICE_ROOM | 0x630 | 0x630 | unchanged |
| RR_OFF_BATTLE_PLAYER_SLOTS | 0x4D0 | 0x4D0 | unchanged |
| RR_OFF_VOICE_ROOM_PARTICIPANTS | 0x38 | 0x38 | unchanged |
| RR_OFF_VOICE_STRING_MAP | 0x18 | 0x18 | unchanged |
| RR_OFF_VOICE_SLOT | 0x38 | 0x38 | unchanged |
| RR_OFF_VOICE_HIDE_ID | 0x64 | 0x64 | kept-old: HideObjectEntityId rimosso da VoiceChatBattleParticipantModel (campi terminano a 0x60); rr_hiding.h legge 0x64 (padding adiacente) |
| RR_OFF_VOICE_USER_ID | 0x18 | 0x18 | unchanged |
| RR_OFF_VOICE_SPEAKING | 0x21 | 0x21 | unchanged |
| RR_OFF_SLOTS_DICTIONARY | 0x10 | 0x10 | unchanged |
| RR_OFF_SLOT_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_SLOT_DESC | 0x18 | 0x18 | unchanged |
| RR_OFF_SLOT_ENTITY_ID | 0x20 | 0x20 | unchanged |
| RR_OFF_SLOT_NICKNAME | 0x30 | 0x30 | kept-old: Nickname rinominato ClanTag: stesso offset 0x30, stesso contratto IPrimitiveData<string> |
| RR_OFF_SLOT_USER_ID | 0x38 | 0x38 | unchanged |
| RR_OFF_SEATS_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_SEAT_OCCUPIED | 0x20 | 0x20 | unchanged |
| RR_OFF_SEAT_ENTITY_ID | 0x28 | 0x28 | unchanged |
| RR_OFF_CAR_ID | 0x10 | 0x10 | unchanged |
| RR_OFF_CAR_OWNER_ROLE | 0x48 | 0x48 | unchanged |
| RR_OFF_CAR_DESC | 0x78 | 0x78 | unchanged |
| RR_OFF_CAR_TRANSFORM | 0xC0 | 0xC0 | unchanged |
| RR_OFF_CAR_SEATS | 0xE0 | 0xE0 | unchanged |
| RR_OFF_HELI_ID | 0x10 | 0x10 | unchanged |
| RR_OFF_HELI_OWNER_ROLE | 0xE8 | 0xE8 | unchanged |
| RR_OFF_HELI_DESC | 0x48 | 0x48 | unchanged |
| RR_OFF_HELI_TRANSFORM | 0x70 | 0x70 | unchanged |
| RR_OFF_HELI_SEATS | 0x90 | 0x90 | unchanged |
| RR_OFF_ENTRY_GAME | 0x28 | 0x28 | unchanged |
| RR_OFF_GAME_MODEL | 0xE0 | 0xE0 | unchanged |
| RR_OFF_GAME_BATTLE | 0x10 | 0x10 | unchanged |
| RR_OFF_BATTLE_ENTITIES | 0x90 | 0x90 | unchanged |
| RR_OFF_BATTLE_CAMERA | 0x358 | 0x358 | unchanged |
| RR_OFF_BATTLE_AIM | 0x198 | 0x198 | unchanged |
| RR_OFF_BATTLE_WORLD | 0x60 | 0x60 | unchanged |
| RR_OFF_BATTLE_MODELS | 0x50 | 0x50 | unchanged |
| RR_OFF_BATTLE_SLOTS | 0x80 | 0x80 | unchanged |
| RR_OFF_VIEWS_BATTLE | 0x18 | 0x18 | unchanged |
| RR_OFF_OWNER_VIEWS | 0x90 | 0x90 | unchanged |
| RR_OFF_VIEWS_MODEL | 0x70 | 0x70 | unchanged |
| RR_OFF_VIEWS_CHARACTERS | 0x110 | 0x110 | unchanged |
| RR_OFF_VIEWS_CARS | 0x118 | 0x118 | unchanged |
| RR_OFF_VIEWS_HELICOPTERS | 0x120 | 0x120 | unchanged |
| RR_OFF_AIM_BATTLE | 0x30 | 0x30 | unchanged |
| RR_OFF_AIM_BRAIN | 0x48 | 0x48 | unchanged |
| RR_OFF_GAME_START_PROCESSOR | 0x98 | 0x98 | unchanged |
| RR_OFF_LOCATION_CARGO_VIEWS | 0x280 | 0x280 | unchanged |
| RR_OFF_LOCATION_LOOT_VIEWS | 0x200 | 0x200 | unchanged |
| RR_OFF_LOCATION_NODE_VIEWS | 0x270 | 0x270 | unchanged |
| RR_OFF_COMMON_IS_DEAD | 0xE0 | 0xE0 | unchanged |
| RR_OFF_COMMON_KNOCKOUT_PHASE | 0x160 | 0x160 | unchanged |
| RR_OFF_KNOCKOUT_PHASE_DATA | 0x18 | 0x18 | unchanged |
| RR_OFF_SLOT_PUBLIC_ID | 0x28 | 0x28 | unchanged |
| RR_OFF_BATTLE_PARTY_ACCESS | 0x448 | 0x448 | unchanged |
| RR_OFF_CLIENT_PARTY_MODEL | 0x18 | 0x18 | unchanged |
| RR_OFF_PARTY_ACTUAL_MEMBERS | 0x38 | 0x38 | unchanged |
| RR_OFF_PARTY_HAS_PARTY | 0x60 | 0x60 | unchanged |
| RR_OFF_PARTY_PLAYER_MEMBER | 0x80 | 0x80 | unchanged |
| RR_OFF_PARTY_MEMBER_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_PARTY_MEMBER_PUBLIC_ID | 0x20 | 0x20 | unchanged |
| RR_OFF_BATTLE_TEAM_CACHE | 0x400 | 0x400 | unchanged |
| RR_OFF_TEAM_ATTACKERS | 0x10 | 0x10 | unchanged |
| RR_OFF_TEAM_DEFENDERS | 0x18 | 0x18 | unchanged |
| RR_OFF_TEAM_MEMBERS_BY_SLOT | 0x20 | 0x20 | unchanged |
| RR_OFF_TEAM_MEMBER_DATA | 0x10 | 0x10 | unchanged |
| RR_OFF_TEAM_MEMBER_SLOT | 0x30 | 0x30 | unchanged |
| RR_OFF_KNOCKED_STATIC | 0x8 | 0x8 | unchanged |
| RR_OFF_REVIVED_STATIC | 0x10 | 0x10 | unchanged |

## RR_SF_* / RR_NATIVE_* — candidati euristici (storico, superseduti dai valori verificati)

| Define | Classe | Metodi | Cella nuova | Riferimenti | df | Delta vs vecchia |
|---|---|---|---|---|---|---|
| RR_NATIVE_INVENTORY_SLOT_GET | InventorySlotDescription | 3 | 0x744B818 | 3 | 2 | +58523368 |
| RR_NATIVE_MOVE_CLASS_REF | MoveItemAction | 4 | 0x74B6A18 | 4 | 2 | +112719304 |
| RR_NATIVE_REPLICATION_CLASS | ReplicationUtil | 4 | 0x74A4800 | 4 | 3 | -102840 |
| RR_SF_BATTLECAMERAMODEL | BattleCameraModel | 17 | 0x7456620 | 17 | 12 | -7712 |
| RR_SF_BATTLECHARACTERMODEL | BattleCharacterModel | 107 | 0x74A3838 | 100 | 53 | +293960 |
| RR_SF_GAMEMODELS | GameModels | 5 | 0x742C000 | 5 | 5 | -573720 |
| RR_SF_INVENTORYSLOT | InventorySlot | 17 | 0x7431338 | 17 | 15 | -151304 |
| RR_SF_USEENTITYCOMMANDDESCRIPTION | UseEntityCommandDescription | 74 | 0x743E400 | 74 | 73 | -409320 |
| RR_SF_WORLDENTITIESMODEL | WorldEntitiesModel | 348 | 0x74C9668 | 348 | 261 | -70784 |
| RR_SF_WORLDMODEL | WorldModel | 20 | 0x7451200 | 17 | 1 | -14374440 |

### Candidati cella (top 5 per classe)

- **RR_NATIVE_INVENTORY_SLOT_GET** (InventorySlotDescription, 3 metodi): 0x74B7898 ×3, 0x7431958 ×3, 0x74A3B08 ×3, 0x74EEBD0 ×3, 0x7491C30 ×3 — scelta 0x744B818 (df=2)
- **RR_NATIVE_MOVE_CLASS_REF** (MoveItemAction, 4 metodi): 0x74FCB50 ×4, 0x7427E08 ×3, 0x7427C90 ×3, 0x78FD2B8 ×3, 0x78FD2D8 ×3 — scelta 0x74B6A18 (df=2)
- **RR_NATIVE_REPLICATION_CLASS** (ReplicationUtil, 4 metodi): 0x78FD370 ×4, 0x74A4800 ×3, 0x74D7808 ×3, 0x748F808 ×3, 0x750B008 ×3 — scelta 0x74A4800 (df=3)
- **RR_SF_BATTLECAMERAMODEL** (BattleCameraModel, 17 metodi): 0x74C21E8 ×17, 0x74239E8 ×17, 0x74FCB50 ×17, 0x74EEF50 ×17, 0x74B8118 ×16 — scelta 0x7456620 (df=12)
- **RR_SF_BATTLECHARACTERMODEL** (BattleCharacterModel, 107 metodi): 0x74FCB50 ×100, 0x74239E8 ×87, 0x7519160 ×84, 0x74EDCD0 ×84, 0x7518CF8 ×84 — scelta 0x74A3838 (df=53)
- **RR_SF_GAMEMODELS** (GameModels, 5 metodi): 0x742C000 ×5, 0x7454000 ×5, 0x747A000 ×5, 0x748E010 ×5, 0x7514010 ×5 — scelta 0x742C000 (df=5)
- **RR_SF_INVENTORYSLOT** (InventorySlot, 17 metodi): 0x74FCB50 ×17, 0x74288E0 ×15, 0x74308F8 ×15, 0x74B8118 ×15, 0x746B9D8 ×15 — scelta 0x7431338 (df=15)
- **RR_SF_USEENTITYCOMMANDDESCRIPTION** (UseEntityCommandDescription, 74 metodi): 0x74FCB50 ×74, 0x78FD370 ×74, 0x74FFFD0 ×74, 0x743E400 ×73, 0x7469800 ×73 — scelta 0x743E400 (df=73)
- **RR_SF_WORLDENTITIESMODEL** (WorldEntitiesModel, 348 metodi): 0x74FCB50 ×348, 0x74FFFD0 ×276, 0x74B8118 ×269, 0x74C9668 ×261, 0x74E86C8 ×261 — scelta 0x74C9668 (df=261)
- **RR_SF_WORLDMODEL** (WorldModel, 20 metodi): 0x78FD370 ×17, 0x74FCB50 ×15, 0x75007C8 ×14, 0x78FD320 ×14, 0x74DC058 ×13 — scelta 0x7451200 (df=1)

### Candidati NULL_COST (33 C0 C3)

- 0x741930 — `TattooUnlockViewClip::get_clipCaps` (score 0)

## Valori tenuti (campo rimosso/rinominato upstream)

- **RR_OFF_FC_BRAIN_ACTIVE** (0xA0): mActiveCameraPreviousFrame rimosso da CinemachineBrain; il consumer freecam degrada tramite i check u_is()
- **RR_OFF_FC_BLEND_STATE** (0xE0): CinemachineBlendListCamera assente dal dump nuovo; nessun consumer del define
- **RR_OFF_VOICE_HIDE_ID** (0x64): HideObjectEntityId rimosso da VoiceChatBattleParticipantModel (campi terminano a 0x60); rr_hiding.h legge 0x64 (padding adiacente)
- **RR_OFF_SLOT_NICKNAME** (0x30): Nickname rinominato ClanTag: stesso offset 0x30, stesso contratto IPrimitiveData<string>
