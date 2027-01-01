# Arbeitsauftrag
Bei der Bearbeitung von Entwicklungsaufträgen
ist der Skill task-knowledge-management anzuwenden.

Vorhandenes Projektwissen ist vor Änderungen
zu berücksichtigen. Nach Abschluss sind neue,
verifizierte und wiederverwendbare Erkenntnisse
in den passenden Projekt-Skills zu pflegen.

Die projektspezifische Umsetzung und Validierung ist im Skill
`.github/skills/database-account-structures/SKILL.md` dokumentiert.


## Datenbankstrukturen anpassen
Die Datenbankstruktur muss angepasst werden um eine konsitente Namensgebung einzuhalten.

- Tabellen der Hades-Star-Erweiterung tragen das Präfix `hs_`. Die Bestandsnamen
  `game_accounts`, `donation_channels`, `donation_channel_types`, `donations`
  und `registration_*` werden per neuer Alembic-Revision in `hs_accounts`,
  `hs_donation_*` und `hs_registration_*` umbenannt. HmWz-Core-Tabellen bleiben
  neutral.
- Historische Alembic-Revisionen und der nachfolgende Datenbankdump bleiben
  unverändert. Die Tabellen werden datenbewahrend umbenannt.

- Einzuhaltende Namenskonvention: snake-case
  - Tabellennamen und Strukturen sind dahin gehend anzupassen
  - die Anpassungen müssen vollumfänglich geprüft werden, weil kritisch

- Discord User sind als Member zu führen
  - member = discord.userid
  - member_name = discord.username
  - member_display_name = discord.user.display_name

- Ingame Accounts werden als account geführt
  - account= acount id
    - diese wird aktuell nicht aktiv verwendet, weil eine verifizierung noch nicht implemntiert ist, dies ist nicht deine Aufgabe und wird in einem anderem Task behandelt werden.
  - account_name = account name

- Der Wechsel zu SQLAlchemy/Alembic ist bereits Bestandteil des Produktionsstands.
  - PostgreSQL und SQLite werden darüber verwaltet.
  - Alte SQL-Legacy-Migrationsmuster sind daher obsolet.
  - PostgreSQL und SQLite können produktiv eingesetzt werden, PostgreSQL wird jedoch bevorzugt.
    - SQLite ist eher für schnelle Tests und die Entwicklung vorgesehen.

> Aktueller DB Stand - Postgresql
```
-- Adminer 5.2.1 PostgreSQL 17.12 dump

DROP FUNCTION IF EXISTS "citext";;
CREATE FUNCTION "citext" () RETURNS citext LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citext";;
CREATE FUNCTION "citext" () RETURNS citext LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citext";;
CREATE FUNCTION "citext" () RETURNS citext LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citext_cmp";;
CREATE FUNCTION "citext_cmp" () RETURNS int4 LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_eq";;
CREATE FUNCTION "citext_eq" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_ge";;
CREATE FUNCTION "citext_ge" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_gt";;
CREATE FUNCTION "citext_gt" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_hash";;
CREATE FUNCTION "citext_hash" () RETURNS int4 LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_hash_extended";;
CREATE FUNCTION "citext_hash_extended" () RETURNS int8 LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_larger";;
CREATE FUNCTION "citext_larger" () RETURNS citext LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_le";;
CREATE FUNCTION "citext_le" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_lt";;
CREATE FUNCTION "citext_lt" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_ne";;
CREATE FUNCTION "citext_ne" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_pattern_cmp";;
CREATE FUNCTION "citext_pattern_cmp" () RETURNS int4 LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_pattern_ge";;
CREATE FUNCTION "citext_pattern_ge" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_pattern_gt";;
CREATE FUNCTION "citext_pattern_gt" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_pattern_le";;
CREATE FUNCTION "citext_pattern_le" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_pattern_lt";;
CREATE FUNCTION "citext_pattern_lt" () RETURNS bool LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citext_smaller";;
CREATE FUNCTION "citext_smaller" () RETURNS citext LANGUAGE c AS '';

DROP FUNCTION IF EXISTS "citextin";;
CREATE FUNCTION "citextin" () RETURNS citext LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citextout";;
CREATE FUNCTION "citextout" () RETURNS cstring LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citextrecv";;
CREATE FUNCTION "citextrecv" () RETURNS citext LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "citextsend";;
CREATE FUNCTION "citextsend" () RETURNS bytea LANGUAGE internal AS '';

DROP  IF EXISTS "max";;
CREATE  "max" () LANGUAGE internal AS '';

DROP  IF EXISTS "min";;
CREATE  "min" () LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "regexp_match";;
CREATE FUNCTION "regexp_match" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_match";;
CREATE FUNCTION "regexp_match" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_matches";;
CREATE FUNCTION "regexp_matches" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_matches";;
CREATE FUNCTION "regexp_matches" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_replace";;
CREATE FUNCTION "regexp_replace" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_replace";;
CREATE FUNCTION "regexp_replace" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_split_to_array";;
CREATE FUNCTION "regexp_split_to_array" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_split_to_array";;
CREATE FUNCTION "regexp_split_to_array" () RETURNS _text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_split_to_table";;
CREATE FUNCTION "regexp_split_to_table" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "regexp_split_to_table";;
CREATE FUNCTION "regexp_split_to_table" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "replace";;
CREATE FUNCTION "replace" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "split_part";;
CREATE FUNCTION "split_part" () RETURNS text LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "strpos";;
CREATE FUNCTION "strpos" () RETURNS int4 LANGUAGE sql AS '';

DROP FUNCTION IF EXISTS "texticlike";;
CREATE FUNCTION "texticlike" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticlike";;
CREATE FUNCTION "texticlike" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticnlike";;
CREATE FUNCTION "texticnlike" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticnlike";;
CREATE FUNCTION "texticnlike" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticregexeq";;
CREATE FUNCTION "texticregexeq" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticregexeq";;
CREATE FUNCTION "texticregexeq" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticregexne";;
CREATE FUNCTION "texticregexne" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "texticregexne";;
CREATE FUNCTION "texticregexne" () RETURNS bool LANGUAGE internal AS '';

DROP FUNCTION IF EXISTS "translate";;
CREATE FUNCTION "translate" () RETURNS text LANGUAGE sql AS '';

DROP TABLE IF EXISTS "alembic_version";
CREATE TABLE "public"."alembic_version" (
    "version_num" character varying(32) NOT NULL,
    CONSTRAINT "alembic_version_pkc" PRIMARY KEY ("version_num")
) WITH (oids = false);


DROP TABLE IF EXISTS "donation_channel_types";
CREATE TABLE "public"."donation_channel_types" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "name" text NOT NULL,
    "kind" character varying(64) NOT NULL,
    "unit" character varying(64) NOT NULL,
    "inputmode" character varying(64) NOT NULL,
    "choices" text DEFAULT '[]' NOT NULL,
    "timereductions" text DEFAULT '[]' NOT NULL,
    CONSTRAINT "donation_channel_types_pkey" PRIMARY KEY ("guild", "channel")
) WITH (oids = false);


DROP TABLE IF EXISTS "donation_channels";
CREATE TABLE "public"."donation_channels" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "message" bigint,
    "rankingmessage" bigint,
    "summarymessage" bigint,
    "title" text DEFAULT 'Donations' NOT NULL,
    "description" text DEFAULT '' NOT NULL,
    "goalhours" integer,
    "recentlimit" integer DEFAULT '20' NOT NULL,
    "showranking" integer DEFAULT '0' NOT NULL,
    "rushstartat" text,
    "currentcycle" integer DEFAULT '1' NOT NULL,
    "timezone" character varying(128) DEFAULT 'UTC' NOT NULL,
    "showdonations" integer DEFAULT '1' NOT NULL,
    "donationsenabled" integer DEFAULT '1' NOT NULL,
    "exportchannel" bigint,
    "targetat" text,
    "rankingchannel" bigint,
    CONSTRAINT "donation_channels_pkey" PRIMARY KEY ("guild", "channel")
) WITH (oids = false);


DROP TABLE IF EXISTS "donations";
DROP SEQUENCE IF EXISTS donations_id_seq;
CREATE SEQUENCE donations_id_seq INCREMENT 1 MINVALUE 1 MAXVALUE 2147483647 CACHE 1;

CREATE TABLE "public"."donations" (
    "id" integer DEFAULT nextval('donations_id_seq') NOT NULL,
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "member" bigint NOT NULL,
    "membername" text NOT NULL,
    "typename" text NOT NULL,
    "amount" text NOT NULL,
    "unit" character varying(64) NOT NULL,
    "timereduction" text,
    "cycle" integer DEFAULT '1' NOT NULL,
    "createdat" text DEFAULT 'CURRENT_TIMESTAMP' NOT NULL,
    CONSTRAINT "donations_pkey" PRIMARY KEY ("id")
) WITH (oids = false);

CREATE INDEX ix_donations_guild_channel ON public.donations USING btree (guild, channel, id);


DROP TABLE IF EXISTS "gameaccounts";
CREATE TABLE "public"."gameaccounts" (
    "guild" bigint NOT NULL,
    "member_id" bigint NOT NULL,
    "account" citext NOT NULL,
    "member_name" text DEFAULT '' NOT NULL,
    "account_id" character varying(64),
    "isMain" boolean DEFAULT false NOT NULL,
    CONSTRAINT "gameaccounts_pkey" PRIMARY KEY ("guild", "member_id", "account")
) WITH (oids = false);

CREATE UNIQUE INDEX gameaccounts_guild_account_key ON public.gameaccounts USING btree (guild, account);

CREATE UNIQUE INDEX uq_gameaccounts_guild_account_id ON public.gameaccounts USING btree (guild, account_id);


DROP TABLE IF EXISTS "hsqsbases";
CREATE TABLE "public"."hsqsbases" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "reportkey" citext NOT NULL,
    "phase" integer NOT NULL,
    "member" bigint NOT NULL,
    "account" citext,
    "displayname" text NOT NULL,
    "createdat" bigint NOT NULL,
    CONSTRAINT "hsqsbases_pkey" PRIMARY KEY ("guild", "channel", "reportkey")
) WITH (oids = false);


DROP TABLE IF EXISTS "hsqsboosts";
CREATE TABLE "public"."hsqsboosts" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "eventkey" character varying(255) NOT NULL,
    "playername" character varying(255) NOT NULL,
    "createdat" bigint NOT NULL,
    CONSTRAINT "hsqsboosts_pkey" PRIMARY KEY ("guild", "channel", "eventkey")
) WITH (oids = false);


DROP TABLE IF EXISTS "hsqsevents";
CREATE TABLE "public"."hsqsevents" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "role" bigint NOT NULL,
    "date" text NOT NULL,
    "timezone" character varying(128) NOT NULL,
    "message" bigint,
    "basesmessage" bigint,
    "eruptionstart" integer DEFAULT '0' NOT NULL,
    "startnotified" integer DEFAULT '0' NOT NULL,
    "endnotified" integer DEFAULT '0' NOT NULL,
    "state" character varying(32) DEFAULT 'active' NOT NULL,
    "pingstart" integer DEFAULT '1' NOT NULL,
    "pingend" integer DEFAULT '1' NOT NULL,
    "pinggoal" integer DEFAULT '1' NOT NULL,
    "pingphasestart" integer DEFAULT '1' NOT NULL,
    "hswebhookactive" integer DEFAULT '0' NOT NULL,
    "hscorporationname" text,
    "missionenabled" integer DEFAULT '0' NOT NULL,
    "missionthread" bigint,
    "iceplanetboostenabled" integer DEFAULT '0' NOT NULL,
    "iceplanetboostthread" bigint,
    "iceplanetboostmessage" bigint,
    CONSTRAINT "hsqsevents_pkey" PRIMARY KEY ("guild", "channel")
) WITH (oids = false);


DROP TABLE IF EXISTS "hsqsmembers";
CREATE TABLE "public"."hsqsmembers" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "phase" integer NOT NULL,
    "member" bigint NOT NULL,
    "gameaccount" citext DEFAULT '' NOT NULL,
    "createdat" bigint DEFAULT '0' NOT NULL,
    CONSTRAINT "hsqsmembers_pkey" PRIMARY KEY ("guild", "channel", "phase", "member", "gameaccount")
) WITH (oids = false);


DROP TABLE IF EXISTS "hsqsphases";
CREATE TABLE "public"."hsqsphases" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "phase" integer NOT NULL,
    "startsat" bigint NOT NULL,
    "thread" bigint,
    "message" bigint,
    "membersmessage" bigint,
    "durationhours" integer DEFAULT '2' NOT NULL,
    "goalnotified" integer DEFAULT '0' NOT NULL,
    "startnotified" integer DEFAULT '0' NOT NULL,
    CONSTRAINT "hsqsphases_pkey" PRIMARY KEY ("guild", "channel", "phase"),
    CONSTRAINT "ck_hs_qs_duration_range" CHECK ((durationhours >= 1) AND (durationhours <= 3)),
    CONSTRAINT "ck_hs_qs_phase_range" CHECK ((phase >= 1) AND (phase <= 5))
) WITH (oids = false);


DROP TABLE IF EXISTS "hswzchannels";
CREATE TABLE "public"."hswzchannels" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    CONSTRAINT "hswzchannels_pkey" PRIMARY KEY ("guild", "channel")
) WITH (oids = false);


DROP TABLE IF EXISTS "hswzroles";
CREATE TABLE "public"."hswzroles" (
    "guild" bigint NOT NULL,
    "role" bigint NOT NULL,
    CONSTRAINT "hswzroles_pkey" PRIMARY KEY ("guild", "role")
) WITH (oids = false);


DROP TABLE IF EXISTS "module_overviews";
CREATE TABLE "public"."module_overviews" (
    "guild" bigint NOT NULL,
    "overviewid" character varying(255) NOT NULL,
    "channel" bigint NOT NULL,
    "message" bigint,
    "title" text NOT NULL,
    "description" text NOT NULL,
    "buttons" text DEFAULT '[]' NOT NULL,
    CONSTRAINT "module_overviews_pkey" PRIMARY KEY ("guild", "overviewid")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_members";
CREATE TABLE "public"."registration_members" (
    "guild" bigint NOT NULL,
    "channel" bigint DEFAULT '0' NOT NULL,
    "member" bigint NOT NULL,
    "alias" citext DEFAULT '' NOT NULL,
    "role" bigint,
    "timestamp" text DEFAULT 'CURRENT_TIMESTAMP',
    "memberusername" text,
    "memberdisplayname" text,
    "rolename" text,
    CONSTRAINT "registration_members_pkey" PRIMARY KEY ("guild", "channel", "member", "alias")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_messages";
CREATE TABLE "public"."registration_messages" (
    "guild" bigint NOT NULL,
    "message" bigint NOT NULL,
    "channel" bigint,
    "title" text,
    "text" text,
    CONSTRAINT "registration_messages_pkey" PRIMARY KEY ("guild", "message")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_roles";
CREATE TABLE "public"."registration_roles" (
    "guild" bigint NOT NULL,
    "role" bigint NOT NULL,
    "channel" bigint DEFAULT '0' NOT NULL,
    "permanent" boolean,
    "score" integer DEFAULT '1' NOT NULL,
    CONSTRAINT "registration_roles_pkey" PRIMARY KEY ("guild", "role")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_settings";
CREATE TABLE "public"."registration_settings" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "message" bigint,
    "title" text,
    "description" text,
    "showlockemojis" integer DEFAULT '1' NOT NULL,
    CONSTRAINT "registration_settings_pkey" PRIMARY KEY ("guild", "channel")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_snapshot_channel";
DROP SEQUENCE IF EXISTS registration_snapshot_channel_guild_seq;
CREATE SEQUENCE registration_snapshot_channel_guild_seq INCREMENT 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;

CREATE TABLE "public"."registration_snapshot_channel" (
    "guild" bigint DEFAULT nextval('registration_snapshot_channel_guild_seq') NOT NULL,
    "channel" bigint NOT NULL,
    CONSTRAINT "registration_snapshot_channel_pkey" PRIMARY KEY ("guild")
) WITH (oids = false);


DROP TABLE IF EXISTS "registration_snapshot_messages";
CREATE TABLE "public"."registration_snapshot_messages" (
    "guild" bigint NOT NULL,
    "sourcechannel" bigint NOT NULL,
    "destinationchannel" bigint NOT NULL,
    "message" bigint NOT NULL,
    CONSTRAINT "registration_snapshot_messages_pkey" PRIMARY KEY ("guild", "sourcechannel", "destinationchannel")
) WITH (oids = false);


DROP TABLE IF EXISTS "servers";
DROP SEQUENCE IF EXISTS servers_guild_seq;
CREATE SEQUENCE servers_guild_seq INCREMENT 1 MINVALUE 1 MAXVALUE 9223372036854775807 CACHE 1;

CREATE TABLE "public"."servers" (
    "guild" bigint DEFAULT nextval('servers_guild_seq') NOT NULL,
    "name" text,
    "timezone" character varying(128) DEFAULT 'Europe/Berlin' NOT NULL,
    CONSTRAINT "servers_pkey" PRIMARY KEY ("guild")
) WITH (oids = false);


DROP TABLE IF EXISTS "snapshot_channels";
CREATE TABLE "public"."snapshot_channels" (
    "guild" bigint NOT NULL,
    "channel" bigint NOT NULL,
    "direction" character varying(16) NOT NULL,
    "name" text,
    "enabled" boolean DEFAULT true NOT NULL,
    CONSTRAINT "snapshot_channels_pkey" PRIMARY KEY ("guild", "channel", "direction"),
    CONSTRAINT "ck_snapshot_direction" CHECK ((direction)::text = ANY ((ARRAY['read'::character varying, 'write'::character varying])::text[]))
) WITH (oids = false);


DROP TABLE IF EXISTS "snapshot_routes";
CREATE TABLE "public"."snapshot_routes" (
    "guild" bigint NOT NULL,
    "modulekey" character varying(64) NOT NULL,
    "sourcechannel" bigint DEFAULT '0' NOT NULL,
    "channel" bigint NOT NULL,
    "direction" character varying(16) NOT NULL,
    "enabled" boolean DEFAULT true NOT NULL,
    CONSTRAINT "snapshot_routes_pkey" PRIMARY KEY ("guild", "modulekey", "sourcechannel", "channel", "direction"),
    CONSTRAINT "ck_route_direction" CHECK ((direction)::text = ANY ((ARRAY['read'::character varying, 'write'::character varying])::text[]))
) WITH (oids = false);


ALTER TABLE ONLY "public"."hsqsbases" ADD CONSTRAINT "hsqsbases_guild_channel_phase_fkey" FOREIGN KEY (guild, channel, phase) REFERENCES hsqsphases(guild, channel, phase) ON DELETE CASCADE NOT DEFERRABLE;

ALTER TABLE ONLY "public"."hsqsboosts" ADD CONSTRAINT "hsqsboosts_guild_channel_fkey" FOREIGN KEY (guild, channel) REFERENCES hsqsevents(guild, channel) ON DELETE CASCADE NOT DEFERRABLE;

ALTER TABLE ONLY "public"."hsqsmembers" ADD CONSTRAINT "hsqsmembers_guild_channel_phase_fkey" FOREIGN KEY (guild, channel, phase) REFERENCES hsqsphases(guild, channel, phase) ON DELETE CASCADE NOT DEFERRABLE;

ALTER TABLE ONLY "public"."hsqsphases" ADD CONSTRAINT "hsqsphases_guild_channel_fkey" FOREIGN KEY (guild, channel) REFERENCES hsqsevents(guild, channel) ON DELETE CASCADE NOT DEFERRABLE;

ALTER TABLE ONLY "public"."hswzchannels" ADD CONSTRAINT "hswzchannels_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

ALTER TABLE ONLY "public"."hswzroles" ADD CONSTRAINT "hswzroles_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

ALTER TABLE ONLY "public"."registration_messages" ADD CONSTRAINT "registration_messages_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

ALTER TABLE ONLY "public"."registration_settings" ADD CONSTRAINT "registration_settings_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

ALTER TABLE ONLY "public"."snapshot_channels" ADD CONSTRAINT "snapshot_channels_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

ALTER TABLE ONLY "public"."snapshot_routes" ADD CONSTRAINT "snapshot_routes_guild_channel_direction_fkey" FOREIGN KEY (guild, channel, direction) REFERENCES snapshot_channels(guild, channel, direction) ON DELETE CASCADE NOT DEFERRABLE;
ALTER TABLE ONLY "public"."snapshot_routes" ADD CONSTRAINT "snapshot_routes_guild_fkey" FOREIGN KEY (guild) REFERENCES servers(guild) NOT DEFERRABLE;

-- 2026-12-30 12:44:53 UTC

```