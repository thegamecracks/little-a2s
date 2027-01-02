# Server queries

Source: <https://developer.valvesoftware.com/wiki/Server_queries> (oldid 523892), last edited 14 October 2026.

## Data Types

All server queries consist of five basic types of data packed together into a data stream. All types are little endian, which is the default on most languages on x86 CPUs. Java users should use ByteBuffer to convert.

| Name                                                                                                                      | Description                                                      |
| ------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| [byte](https://developer.valvesoftware.com/wiki/Byte "Byte")                                                              | 8 bit character or unsigned integer                              |
| [short](https://developer.valvesoftware.com/wiki/Short "Short")                                                           | 16 bit signed integer                                            |
| [long](https://developer.valvesoftware.com/wiki/Long "Long")                                                              | 32 bit signed integer                                            |
| [float](https://developer.valvesoftware.com/wiki/Float "Float")                                                           | 32 bit floating point                                            |
| [long](https://developer.valvesoftware.com/wiki/Long "Long") [long](https://developer.valvesoftware.com/wiki/Long "Long") | 64 bit unsigned integer                                          |
| [string](https://developer.valvesoftware.com/wiki/String "String")                                                        | variable-length byte field, encoded in UTF-8, terminated by 0x00 |

## Protocol

Steam uses a packet size of up to 1400 bytes + IP/UDP headers. If a request or response needs more packets for the data it starts the packets with an additional header.

2023-07-10: Rust has been observed breaking this, sending packets up to the maximum IP size (64KB).

### Simple Response Format

| Data    | Type                                                         | Comment                                                |
| ------- | ------------------------------------------------------------ | ------------------------------------------------------ |
| Header  | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Always equal to -1 (0xFFFFFFFF). Means it isn't split. |
| Payload |                                                              |                                                        |

### Multi-packet Response Format

#### [Goldsource](https://developer.valvesoftware.com/wiki/Goldsource "Goldsource") Server

| Data          | Type                                                         | Comment                                                                                                                                    |
| ------------- | ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Header        | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Always equal to -2 (0xFFFFFFFE). Means the packet is split.                                                                                |
| ID            | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Unique number assigned by server per answer.                                                                                               |
| Packet number | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | Upper 4 bits represent the number of the current packet (starting at 0) and bottom 4 bits represent the total number of packets (2 to 15). |
| Payload       |                                                              |                                                                                                                                            |

#### [Source](https://developer.valvesoftware.com/wiki/Source "Source") Server

<table class="standard-table">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Header</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Always equal to -2 (0xFFFFFFFE). Means the packet is split.
</td></tr>
<tr>
<td>ID</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Same as the <a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Goldsource" title="Goldsource">Goldsource</a> server meaning. However, if the <span style="position:relative;top:-.1em;margin-inline:0 .5ch"><a href="http://en.wikipedia.org/wiki/most_significant_bit" title="wikipedia:most significant bit"><img alt="" data-file-height="256" data-file-width="256" decoding="async" height="16" src="assets/2026-10-14-valve-server-queries-wikipedia-icon.png" srcset="assets/2026-10-14-valve-server-queries-wikipedia-icon-24.png 1.5x, assets/2026-10-14-valve-server-queries-wikipedia-icon-32.png 2x" width="16"></a></span><a class="extiw" href="http://en.wikipedia.org/wiki/most_significant_bit" title="wikipedia:most significant bit"><span>most significant bit</span></a> is 1, then the response was compressed with <a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Bzip2" title="Bzip2">bzip2</a> before being cut and sent. Refer to compression procedure below.
</td></tr>
<tr>
<td>Total</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>The total number of packets in the response.
</td></tr>
<tr>
<td>Number</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>The number of the packet. Starts at 0.
</td></tr>
<tr>
<td>Size</td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Short" title="Short">short</a></td>
<td>(<a href="https://developer.valvesoftware.com/wiki/Orange_Box" title="Orange Box">Orange Box</a> Engine and above only.) Maximum size of packet before packet switching occurs. The default value is 1248 bytes (0x04E0), but the server administrator can decrease this. For older engine versions: the maximum and minimum size of the packet was unchangeable. AppIDs which are known not to contain this field: 215, 17550, 17700, and 240 when protocol = 7.
</td></tr>
<tr>
<td colspan="3">This is only present in the first packet of the response and only if the response is being compressed.
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Size</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Size of the whole response once it is decompressed.
</td></tr>
<tr>
<td>CRC32 sum</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>CRC32 checksum of uncompressed response.
</td></tr></tbody></table>
<p>To uncompress this response: collect and assemble all the payloads of the received packets, then pass that into a function like <a class="external text" href="http://www.bzip.org/1.0.3/html/util-fns.html#bzbufftobuffdecompress" rel="nofollow">BZ2_bzBuffToBuffDecompress()</a> in C, <a class="external text" href="http://fr.php.net/manual/fr/function.bzdecompress.php" rel="nofollow">bzdecompress()</a> in PHP, or <a class="external text" href="http://docs.python.org/2/library/bz2.html" rel="nofollow">bz2.decompress()</a> in Python. Compression appears to have been phased out in newer Source games, but is still present in ~2006-era engines.
</p>
</td></tr>
<tr>
<td colspan="3">Payload
</td></tr></tbody></table>

Because UDP packets can arrive in different order or delayed, every packet should be verified by its "ID" and "Number"! Every request or response with or without this header is continued with an integer -1 (0xFFFFFFFF) and the user data. So by reading the first 4 bytes you can decide whether the data is split (-2) or in one packet (-1).

Note: Some titles when using the split packet method have been observed erroneously nesting the single message header inside the split payload.

## Requests

The server responds to 5 queries:

**`A2S_INFO`**
Basic information about the server.
**`A2S_PLAYER`**
Details about each player on the server.
**`A2S_RULES`**
The rules the server is using.
**`A2A_PING`**
Ping the server. (DEPRECATED)
**`A2S_SERVERQUERY_GETCHALLENGE`**
Returns a challenge number for use in the player and rules query. (DEPRECATED)

Queries should be sent in UDP packets to the listen port of the server.

## Challenge Mechanism

Servers may respond with the data immediately. However, since this reply is larger than the request, it makes the server vulnerable to a reflection amplification attack. Instead, the server may reply with a challenge to the client using S2C_CHALLENGE ('A' or 0x41). In that case, the client should repeat the request by appending the challenge number. This change was introduced in December 2020 to address the reflection attack vulnerability, and all clients are encouraged to support the new protocol. See [this post](https://steamcommunity.com/discussions/forum/14/2974028351344359625/) for more info.

Previously the structure of this document made it seem that only A2S_INFO messages would be responded with in this manner, however ANY of the queries made MAY result in a \`S2C_CHALLENGE\` response if either the challenge was omitted, is wrong, or has expired.

### A2S_INFO

Retrieves information about the server including, but not limited to: its name, the map currently being played, and the number of players.

l4d2 server 2.2.1.3 update：some server will send challenge number ,it caused hlsw cant get server info;

#### Request Format

| Data      | Type                                                               | Value                                     |
| --------- | ------------------------------------------------------------------ | ----------------------------------------- |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte")       | 'T' (0x54)                                |
| Payload   | [string](https://developer.valvesoftware.com/wiki/String "String") | "Source Engine Query\\0"                  |
| Challenge | [long](https://developer.valvesoftware.com/wiki/Long "Long")       | 4-byte challenge (sometimes -- see below) |

| `FF FF FF FF 54 53 6F 75 72 63 65 20 45 6E 67 69   ÿÿÿÿTSource Engi`<br>`6E 65 20 51 75 65 72 79 00                        ne Query.` |
| ------------------------------------------------------------------------------------------------------------------------------------- |

Example for challenge number:

Server response:

| FF FF FF FF 41 0A 08 5E EA |
| -------------------------- |

You need send :

| FF FF FF FF 54 53 6F 75 72 63 65 20 45 6E 67 69 6E 65 20 51 75 65 72 79 00 0A 08 5E EA |
| -------------------------------------------------------------------------------------- |

NOTE: In the future, additional data may be appended to the request! Do not assume that if a request has extra data, that it is a bogus packet!

NOTE:changed 2021-6-19 13:05:43 :when l4d2 server received some packet from same ip address,it may deined replay

NOTE:some older titles have been observed sending the GoldSource INFO packet AND the newer INFO packet in reply to this.

#### Response Format

![Note.png](assets/2026-10-14-valve-server-queries-note.png)\*\*Note:\*\*Both [SiN 1 Multiplayer](https://developer.valvesoftware.com/wiki/SiN_1_Multiplayer "SiN 1 Multiplayer") and [Rag Doll Kung Fu](https://developer.valvesoftware.com/w/index.php?title=Rag_Doll_Kung_Fu&action=edit&redlink=1 "Rag Doll Kung Fu (page does not exist)") utilise this response protocol.

<table class="standard-table">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Header</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Always equal to 'I' (0x49)
</td></tr>
<tr>
<td>Protocol</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Protocol version used by the server.
</td></tr>
<tr>
<td>Name</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the server.
</td></tr>
<tr>
<td>Map</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Map the server has currently loaded.
</td></tr>
<tr>
<td>Folder</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the folder containing the game files.
</td></tr>
<tr>
<td>Game</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Full name of the game.
</td></tr>
<tr>
<td>ID</td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Short" title="Short">short</a></td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Steam_Application_ID" title="Steam Application ID">Steam Application ID</a> of game.
</td></tr>
<tr>
<td>Players</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Number of players on the server.
</td></tr>
<tr>
<td>Max. Players</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Maximum number of players the server reports it can hold.
</td></tr>
<tr>
<td>Bots</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Number of bots on the server.
</td></tr>
<tr>
<td>Server type</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the type of server: <ul><li>'d' for a dedicated server</li><li>'l' for a non-dedicated server</li><li>'p' for a <a href="https://developer.valvesoftware.com/wiki/SourceTV" title="SourceTV">SourceTV</a> relay (proxy)</li></ul>
</td></tr>
<tr>
<td>Environment</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the operating system of the server: <ul><li>'l' for Linux</li><li>'w' for Windows</li><li>'m' or 'o' for Mac (the code changed after L4D1)</li></ul>
</td></tr>
<tr>
<td>Visibility</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates whether the server requires a password: <ul><li>0 for public</li><li>1 for private</li></ul>
</td></tr>
<tr>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/VAC" title="VAC">VAC</a></td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Specifies whether the server uses VAC: <ul><li>0 for unsecured</li><li>1 for secured</li></ul>
</td></tr>
<tr>
<td colspan="3">These fields only exist in a response if the server is running <a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/The_Ship" title="The Ship">The Ship</a>:
<table style="margin:10px;">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Mode</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the game mode: <ul><li>0 for Hunt</li><li>1 for Elimination</li><li>2 for Duel</li><li>3 for Deathmatch</li><li>4 for VIP Team</li><li>5 for Team Elimination</li></ul>
</td></tr>
<tr>
<td>Witnesses</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>The number of witnesses necessary to have a player arrested.
</td></tr>
<tr>
<td>Duration</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Time (in seconds) before a player is arrested while being witnessed.
</td></tr></tbody></table>
</td></tr>
<tr>
<td>Version</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Version of the game installed on the server.
</td></tr>
<tr>
<td>Extra Data Flag (EDF)</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>If present, this specifies which additional data fields will be included.
</td></tr>
<tr>
<td colspan="3"><b>Only if</b> <code>if ( EDF &amp; 0x80 )</code> proves true:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Port</td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Short" title="Short">short</a></td>
<td>The server's game port number.
</td></tr></tbody></table>
</td></tr>
<tr>
<td colspan="3"><b>Only if</b> <code>if ( EDF &amp; 0x10 )</code> proves true:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td><a href="https://developer.valvesoftware.com/wiki/SteamID" title="SteamID">SteamID</a></td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a> long</td>
<td>Server's SteamID.
</td></tr></tbody></table>
</td></tr>
<tr>
<td colspan="3"><b>Only if</b> <code>if ( EDF &amp; 0x40 )</code> proves true:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Port</td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Short" title="Short">short</a></td>
<td>Spectator port number for <a href="https://developer.valvesoftware.com/wiki/SourceTV" title="SourceTV">SourceTV</a>.
</td></tr>
<tr>
<td>Name</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the spectator server for SourceTV.
</td></tr></tbody></table>
</td></tr>
<tr>
<td colspan="3"><b>Only if</b> <code>if ( EDF &amp; 0x20 )</code> proves true:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Keywords</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Tags that describe the game according to the server (for future use.)
</td></tr></tbody></table>
</td></tr>
<tr>
<td colspan="3"><b>Only if</b> <code>if ( EDF &amp; 0x01 )</code> proves true:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>GameID</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a> long</td>
<td>The server's 64-bit GameID. If this is present, a more accurate AppID is present in the low 24 bits. The earlier AppID could have been truncated as it was forced into 16-bit storage.
</td></tr></tbody></table>
</td></tr></tbody></table>

![Note.png](assets/2026-10-14-valve-server-queries-note.png)**Note:**[Rag Doll Kung Fu](https://developer.valvesoftware.com/w/index.php?title=Rag_Doll_Kung_Fu&action=edit&redlink=1 "Rag Doll Kung Fu (page does not exist)") servers always return 0 for "Server type."

Example response for [Counter-Strike: Source](https://developer.valvesoftware.com/wiki/Counter-Strike:_Source "Counter-Strike: Source"):

| `FF FF FF FF 49 02 67 61 6D 65 32 78 73 2E 63 6F    ÿÿÿÿI.game2xs.co`<br>`6D 20 43 6F 75 6E 74 65 72 2D 53 74 72 69 6B 65    m Counter-Strike`<br>`20 53 6F 75 72 63 65 20 23 31 00 64 65 5F 64 75     Source #1.de_du`<br>`73 74 00 63 73 74 72 69 6B 65 00 43 6F 75 6E 74    st.cstrike.Count`<br>`65 72 2D 53 74 72 69 6B 65 3A 20 53 6F 75 72 63    er-Strike: Sourc`<br>`65 00 F0 00 05 10 04 64 6C 00 00 31 2E 30 2E 30    e......dl..1.0.0`<br>`2E 32 32 00                                        .22.` |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

Example response for [The Ship](https://developer.valvesoftware.com/wiki/The_Ship "The Ship"):

| `FF FF FF FF 49 07 53 68 69 70 20 53 65 72 76 65    ÿÿÿÿI.Ship Serve`<br>`72 00 62 61 74 61 76 69 65 72 00 73 68 69 70 00    r.batavier.ship.`<br>``54 68 65 20 53 68 69 70 00 60 09 01 05 00 6C 77    The Ship.`....lw``<br>`00 00 01 03 03 31 2E 30 2E 30 2E 34 00             .....1.0.0.4.` |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

Example response for [SiN 1 Multiplayer](https://developer.valvesoftware.com/wiki/SiN_1_Multiplayer "SiN 1 Multiplayer"):

| `FF FF FF FF 49 2F 53 65 6E 73 65 6D 61 6E 6E 20    ÿÿÿÿI/Sensemann `<br>`53 69 4E 20 44 4D 00 70 61 72 61 64 6F 78 00 53    SiN DM.paradox.S`<br>`69 4E 20 31 00 53 69 4E 20 31 00 1D 05 00 10 00    iN 1.SiN 1......`<br>`6C 77 00 00 31 2E 30 2E 30 2E 30 00                lw..1.0.0.0.` |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

Example response for [Rag Doll Kung Fu](https://developer.valvesoftware.com/w/index.php?title=Rag_Doll_Kung_Fu&action=edit&redlink=1 "Rag Doll Kung Fu (page does not exist)"):

| `FF FF FF FF 49 FC 54 68 65 20 44 75 64 65 27 73     ÿÿÿÿIüThe Dude's`<br>`20 64 6F 6A 6F 00 53 6F 63 63 65 72 00 52 44 4B      dojo.Soccer.RDK`<br>`46 53 6F 63 63 65 72 00 52 61 67 44 6F 6C 6C 4B     FSoccer.RagDollK`<br>`75 6E 67 46 75 3A 20 53 6F 63 63 65 72 00 EA 03     ungFu: Soccer.ê.`<br>`01 04 00 00 77 00 00 32 2E 33 2E 30 2E 30 00        ....w..2.3.0.0.` |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

##### Obsolete [GoldSource](https://developer.valvesoftware.com/wiki/GoldSource "GoldSource") Response

GoldSource servers reply using the same response as Source servers. Older and pre-Steam servers still reply with the response format below. GoldSource can be distinguished from Source via AppIDs.

<table class="standard-table">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Header</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Always equal to 'm' (0x6D)
</td></tr>
<tr>
<td>Address</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>IP address and port of the server.
</td></tr>
<tr>
<td>Name</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the server.
</td></tr>
<tr>
<td>Map</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Map the server has currently loaded.
</td></tr>
<tr>
<td>Folder</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the folder containing the game files.
</td></tr>
<tr>
<td>Game</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Full name of the game.
</td></tr>
<tr>
<td>Players</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Number of players on the server.
</td></tr>
<tr>
<td>Max. Players</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Maximum number of players the server reports it can hold.
</td></tr>
<tr>
<td>Protocol</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Protocol version used by the server.
</td></tr>
<tr>
<td>Server type</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the type of server: <ul><li>'D' for dedicated server</li><li>'L' for non-dedicated server</li><li>'P' for a HLTV server</li></ul>
</td></tr>
<tr>
<td>Environment</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the operating system of the server: <ul><li>'L' for Linux</li><li>'W' for Windows</li></ul>
</td></tr>
<tr>
<td>Visibility</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates whether the server requires a password: <ul><li>0 for public</li><li>1 for private</li></ul>
</td></tr>
<tr>
<td>Mod</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates whether the game is a mod: <ul><li>0 for <a href="https://developer.valvesoftware.com/wiki/Half-Life" title="Half-Life">Half-Life</a></li><li>1 for Half-Life mod</li></ul>
</td></tr>
<tr>
<td colspan="3">These fields are only present in the response if "Mod" is 1:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Link</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>URL to mod website.
</td></tr>
<tr>
<td>Download Link</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>URL to download the mod.
</td></tr>
<tr>
<td>NULL</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>NULL byte (0x00)
</td></tr>
<tr>
<td>Version</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Version of mod installed on server.
</td></tr>
<tr>
<td>Size</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Space (in bytes) the mod takes up.
</td></tr>
<tr>
<td>Type</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates the type of mod: <ul><li>0 for single <b>and</b> multiplayer mod</li><li>1 for multiplayer <b>only</b> mod</li></ul>
</td></tr>
<tr>
<td>DLL</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Indicates whether mod uses its own DLL: <ul><li>0 if it uses the <a href="https://developer.valvesoftware.com/wiki/Half-Life" title="Half-Life">Half-Life</a> DLL</li><li>1 if it uses its own DLL</li></ul>
</td></tr></tbody></table>
</td></tr>
<tr>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/VAC" title="VAC">VAC</a></td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Specifies whether the server uses VAC: <ul><li>0 for unsecured</li><li>1 for secured</li></ul>
</td></tr>
<tr>
<td>Bots</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Number of bots on the server.
</td></tr></tbody></table>

![Note.png](assets/2026-10-14-valve-server-queries-note.png)\*\*Note:\*\*HLTV servers may respond with a late request that is either incomplete or incorrect if the number of slots is 255.

Example response:

| `FF FF FF FF 6D 37 37 2E 31 31 31 2E 31 39 34 2E    ÿÿÿÿm77.111.194.`<br>`31 31 30 3A 32 37 30 31 35 00 46 52 20 2D 20 56    110:27015.FR - V`<br>`65 72 79 47 61 6D 65 73 2E 6E 65 74 20 2D 20 44    eryGames.net - D`<br>`65 61 74 6D 61 74 63 68 20 2D 20 6F 6E 6C 79 20    eatmatch - only `<br>`73 75 72 66 5F 73 6B 69 20 2D 20 6E 67 52 00 73    surf_ski - ngR.s`<br>`75 72 66 5F 73 6B 69 00 63 73 74 72 69 6B 65 00    urf_ski.cstrike.`<br>`43 6F 75 6E 74 65 72 2D 53 74 72 69 6B 65 00 0C    Counter-Strike..`<br>`12 2F 64 6C 00 01 77 77 77 2E 63 6F 75 6E 74 65    ./dl..www.counte`<br>`72 2D 73 74 72 69 6B 65 2E 6E 65 74 00 00 00 01    r-strike.net....`<br>`00 00 00 00 9E F7 0A 00 01 01 00                   ....ž÷.....` |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

### A2S_PLAYER

This query retrieves information about the players currently on the server. It needs an initial step to acquire a challenge number.

![Note.png](assets/2026-10-14-valve-server-queries-note.png)**Note:**[SourceTV](https://developer.valvesoftware.com/wiki/SourceTV "SourceTV") does not respond to this request.

#### Request Format

| Data      | Type                                                         | Value                                                               |
| --------- | ------------------------------------------------------------ | ------------------------------------------------------------------- |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'U' (0x55)                                                          |
| Challenge | [int](https://developer.valvesoftware.com/wiki/Int "Int")    | Challenge number, or -1 (0xFFFFFFFF) to receive a challenge number. |

Challenge response format:

| Data      | Type                                                         | Value             |
| --------- | ------------------------------------------------------------ | ----------------- |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'A' (0x41)        |
| Challenge | [int](https://developer.valvesoftware.com/wiki/Int "Int")    | Challenge number. |

Example challenge request:

| `FF FF FF FF 55 FF FF FF FF                         ÿÿÿÿUÿÿÿÿ"       ` |
| ---------------------------------------------------------------------- |

Example challenge response:

| `FF FF FF FF 41 4B A1 D5 22                         ÿÿÿÿAÿÿÿÿ"       ` |
| ---------------------------------------------------------------------- |

Example A2S_PLAYER request with the received challenge number:

| `FF FF FF FF 55 4B A1 D5 22                         ÿÿÿÿUÿÿÿÿ"       ` |
| ---------------------------------------------------------------------- |

#### Response Format

<table class="standard-table">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Header</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Always equal to 'D' (0x44)
</td></tr>
<tr>
<td>Players</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Number of players whose information was gathered.
</td></tr>
<tr>
<td colspan="3">For every player in "Players" there is this chunk in the response:
<table style="margin:10px">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Index</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Index of player chunk starting from 0.
</td></tr>
<tr>
<td>Name</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the player.
</td></tr>
<tr>
<td>Score</td>
<td><a href="https://developer.valvesoftware.com/wiki/Long" title="Long">long</a></td>
<td>Player's score (usually "frags" or "kills".)
</td></tr>
<tr>
<td>Duration</td>
<td><a href="https://developer.valvesoftware.com/wiki/Float" title="Float">float</a></td>
<td>Time (in seconds) player has been connected to the server.
</td></tr></tbody></table>
</td></tr></tbody></table>

[The Ship](https://developer.valvesoftware.com/wiki/The_Ship "The Ship") additional player info (comes after the basic information in the packet):

| Data   | Type                                                         | Comment         |
| ------ | ------------------------------------------------------------ | --------------- |
| Deaths | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Player's deaths |
| Money  | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Player's money  |

![Note.png](assets/2026-10-14-valve-server-queries-note.png)\*\*Note:\*\*When a player is trying to connect to a server, they are recorded in the number of players. However, they will not be in the list of player information chunks.

![Warning.png](assets/2026-10-14-valve-server-queries-warning.png)\*\*Warning:\*\*CS:GO Server by default returns only max players and server uptime. You have to change server cvar "host_players_show" in server.cfg to value "2" if you want to revert to old format with players list.

Example response:

| `FF FF FF FF 44 02 01 5B 44 5D 2D 2D 2D 2D 3E 54    ÿÿÿÿD..[D]---->T`<br>`2E 4E 2E 57 3C 2D 2D 2D 2D 00 0E 00 00 00 B4 97    .N.W<----.....´—`<br>`00 44 02 4B 69 6C 6C 65 72 20 21 21 21 00 05 00    .D.Killer !!!...`<br>`00 00 69 24 D9 43                                  ..i$ÙC` |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |

[The Ship](https://developer.valvesoftware.com/wiki/The_Ship "The Ship") response:

| `FF FF FF FF 44 13 00 53 68 69 70 6D 61 74 65 31    ▒▒▒▒D..Shipmate1`<br>`00 00 00 00 00 00 00 80 BF 01 53 68 69 70 6D 61    .......▒▒.Shipma`<br>`74 65 32 00 00 00 00 00 00 00 80 BF 02 53 68 69    te2.......▒▒.Shi`<br>`70 6D 61 74 65 33 00 00 00 00 00 00 00 80 BF 03    pmate3.......▒▒.`<br>`53 68 69 70 6D 61 74 65 34 00 00 00 00 00 00 00    Shipmate4.......`<br>`80 BF 04 53 68 69 70 6D 61 74 65 35 00 00 00 00    ▒▒.Shipmate5....`<br>`00 00 00 80 BF 07 28 31 29 4C 61 6E 64 4C 75 62    ...▒▒.(1)LandLub`<br>`62 65 72 00 00 00 00 00 D3 8E 68 45 00 00 00 00    ber.....ӎhE....`<br>`C4 09 00 00 00 00 00 00 C4 09 00 00 00 00 00 00    ▒.......▒.......`<br>`C4 09 00 00 00 00 00 00 C4 09 00 00 00 00 00 00    ▒.......▒.......`<br>`C4 09 00 00 00 00 00 00 C4 09 00 00                ▒.......▒...    ` |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |

### A2S_RULES

Returns the server rules, or configuration variables in name/value pairs. This query requires an initial challenge step.

The [Console variables](https://developer.valvesoftware.com/wiki/Console_variable "Console variable") included are the ones marked with [FCVAR_NOTIFY](https://developer.valvesoftware.com/wiki/FCVAR_NOTIFY "FCVAR NOTIFY") as well as any additional ones listed in the server configuration.

#### Request Format

| Data      | Type                                                         | Value                                                               |
| --------- | ------------------------------------------------------------ | ------------------------------------------------------------------- |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'V' (0x56)                                                          |
| Challenge | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Challenge number, or -1 (0xFFFFFFFF) to receive a challenge number. |

Challenge response format:

| Data      | Type                                                         | Value             |
| --------- | ------------------------------------------------------------ | ----------------- |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'A' (0x41)        |
| Challenge | [long](https://developer.valvesoftware.com/wiki/Long "Long") | Challenge number. |

Example challenge request:

| `FF FF FF FF 56 FF FF FF FF                         ÿÿÿÿVÿÿÿÿ"       ` |
| ---------------------------------------------------------------------- |

Example challenge response:

| `FF FF FF FF 41 4B A1 D5 22                         ÿÿÿÿVK¡Õ"       ` |
| --------------------------------------------------------------------- |

![Warning.png](assets/2026-10-14-valve-server-queries-warning.png)\*\*Warning:\*\*CS:GO Rules reply is broken since update CSGO 1.32.3.0 (Feb 21, 2014). Before the update rules got truncated when exceeding MTU, after the update rules reply is not sent at all. You can also see a console message: \[NET\] Cannot send connectionless packet to xxx.xxx.xxx.xxx:xxxxx '0x45' exceeding MTU (2644)

Final request that includes the received challenge number:

| `FF FF FF FF 56 4B A1 D5 22                         ÿÿÿÿVK¡Õ"       ` |
| --------------------------------------------------------------------- |

#### Response Format

![Note.png](assets/2026-10-14-valve-server-queries-note.png)\*\*Note:\*\*Responses to this query are usually multi-packeted.

<table class="standard-table">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Header</td>
<td><a href="https://developer.valvesoftware.com/wiki/Byte" title="Byte">byte</a></td>
<td>Always equal to 'E' (0x45)
</td></tr>
<tr>
<td>Rules</td>
<td><a class="mw-redirect" href="https://developer.valvesoftware.com/wiki/Short" title="Short">short</a></td>
<td>Number of rules in the response.
</td></tr>
<tr>
<td colspan="3">For every rule in "Rules" there is this chunk in the response:
<table style="margin:10px;">
<tbody><tr>
<th>Data</th>
<th>Type</th>
<th>Comment
</th></tr>
<tr>
<td>Name</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Name of the rule.
</td></tr>
<tr>
<td>Value</td>
<td><a href="https://developer.valvesoftware.com/wiki/String" title="String">string</a></td>
<td>Value of the rule.
</td></tr></tbody></table>
</td></tr></tbody></table>

### A2A_PING

Ping the server to see if it exists, this can be used to calculate the latency to the server.

![Warning.png](assets/2026-10-14-valve-server-queries-warning.png)\*\*Warning:\*\*According to Valve (see [Talk Page](https://developer.valvesoftware.com/wiki/Talk:Server_queries#A2A_PING_no_longer_supported.3F "Talk:Server queries")), A2A_PING is no longer supported on Counter-Strike: Source and Team Fortress 2 servers, and is considered a deprecated feature.

#### Request Format

| Data   | Type                                                         | Value      |
| ------ | ------------------------------------------------------------ | ---------- |
| Header | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'i' (0x69) |

| `FF FF FF FF 69                                     ÿÿÿÿi           ` |
| --------------------------------------------------------------------- |

#### Response Format

##### [Goldsource](https://developer.valvesoftware.com/wiki/Goldsource "Goldsource") Server

| Data    | Type                                                               | Value      |
| ------- | ------------------------------------------------------------------ | ---------- |
| Header  | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte")       | 'j' (0x6A) |
| Payload | [string](https://developer.valvesoftware.com/wiki/String "String") | Null       |

| `FF FF FF FF 6A 00                                  ÿÿÿÿj.           ` |
| ---------------------------------------------------------------------- |

##### [Source](https://developer.valvesoftware.com/wiki/Source "Source") Server

| Data    | Type                                                               | Value             |
| ------- | ------------------------------------------------------------------ | ----------------- |
| Heading | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte")       | 'j' (0x6A)        |
| Payload | [string](https://developer.valvesoftware.com/wiki/String "String") | '00000000000000.' |

| `FF FF FF FF 6A 30 30 30 30 30 30 30 30 30 30 30    ÿÿÿÿj00000000000`<br>`30 30 30 00                                        000.` |
| ---------------------------------------------------------------------------------------------------------------------------------- |

### A2S_SERVERQUERY_GETCHALLENGE

A2S_PLAYER and A2S_RULES queries both require a challenge number. Formerly, this number could be obtained via an A2S_SERVERQUERY_GETCHALLENGE request. In newer games it no longer works. Instead, issue A2S_PLAYER or A2S_RULES queries with an initial challenge of `-1 (0xFFFFFFFF)` to receive a usable challenge number.

On some engines (confirmed AppIDs: 17510, 17530, 17740, 17550, 17700) it can be used. The format is:

#### Request Format

| Data   | Type                                                         | Value      |
| ------ | ------------------------------------------------------------ | ---------- |
| Header | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | 'W' (0x57) |

| `FF FF FF FF 57                                     ÿÿÿÿW           ` |
| --------------------------------------------------------------------- |

#### Response Format

| Data      | Type                                                         | Comment                        |
| --------- | ------------------------------------------------------------ | ------------------------------ |
| Header    | [byte](https://developer.valvesoftware.com/wiki/Byte "Byte") | Should be equal to 'A' (0x41.) |
| Challenge | [long](https://developer.valvesoftware.com/wiki/Long "Long") | The challenge number to use.   |

Example response:

| `FF FF FF FF 41 4B A1 D5 22                         ÿÿÿÿAK¡Õ"       ` |
| --------------------------------------------------------------------- |

## Implementations

* [@fabricio-191/valve-server-query](https://www.npmjs.com/package/@fabricio-191/valve-server-query) Server, Master Server and RCON protocols implementation for Node.js
* [Steam Server Query](https://www.npmjs.com/package/steam-server-query) Javascript (Node.js) module which implements the Master Server Query Protocol and Game Server Queries
* [Asynchronous Game Query Library](https://github.com/ribasco/async-gamequery-lib) A Java 8 based Asynchronous Game Query Library powered by Netty
* [Source Server Query Library](https://developer.valvesoftware.com/wiki/Source_Server_Query_Library "Source Server Query Library") C library
* [libssq](https://github.com/BinaryAlien/libssq) C library
* [GameServer](http://www.barkerjr.net/gameserver.html) Java library
* [QueryEd](http://queried.sourceforge.net/) Java library
* [Steam Condenser](https://developer.valvesoftware.com/wiki/Steam_Condenser "Steam Condenser") Java, PHP, and Ruby library
* [GameDig](https://github.com/sonicsnes/node-gamedig) Javascript (Node.JS) module
* [Net-SRCDS-Queries](http://search.cpan.org/~masanorih/) Perl module
* [a2squery](https://github.com/linKhehe/a2squery) Python library (Sync/Async - Full support for split and compressed responses for all engines and protocol implementations.)
* [SRCDSpy](https://github.com/TronPaul/srcdspy) Python library
* [SourceLib](http://github.com/frostschutz/SourceLib) Python library
* [python-valve](http://github.com/Holiverh/python-valve) Python library
* [Left4Query](https://github.com/big-oh404/src_l4d2_query) Python library
* [valve-range-query](https://pypi.python.org/pypi/valve-range-query/1.0.4) Python Library for IP range query
* [python-a2s](https://github.com/Yepoleb/python-a2s) Python library (supports async)
* [dayzquery](https://github.com/Yepoleb/dayzquery) Add-on for [python-a2s](https://github.com/Yepoleb/python-a2s) library which parses DayZ-specific binary data in A2S_RULES response
* [SourceStats](https://github.com/atomy/sourcestats/) Source Server Statistics
* [PHP Source Query](https://github.com/xPaw/PHP-Source-Query-Class) PHP library
* [SteamQuery.NET](https://github.com/cemahseri/SteamQuery.NET) .NET/C# Wrapper (Built in .NET 9/.NET Standard 2.0, by cemahseri. Supports Source, GoldSource, and obsolete GoldSource protocols.)
* [QueryMaster](http://querymaster.codeplex.com/) C# library
* [QueryMaster](https://github.com/armageddonapps/QueryMaster) C# library (remaster for .NET Standart 2.0)
* [Okolni-Source-Query](https://github.com/Florian2406/Okolni-Source-Query) C# library (.NET Standard 2.0, Now Support l4d2 2213)
* [A2S](https://github.com/Crytilis/A2S) C# library utilizing NET5. (Currently supports A2S_Info and A2S_Player)
* [aQuery](http://www.codeproject.com/KB/game/Game_Server_Query_DLL.aspx) VB.NET library
* [go-a2s](https://github.com/rumblefrog/go-a2s/) Golang library
* [a2s-rs](https://github.com/rumblefrog/a2s-rs/) Rust library
* [a2s-go](https://github.com/gofurry/a2s-go) \- Golang implementation of A2S server queries. Also available through the [steam-go](https://github.com/gofurry/steam-go) SDK addon.
* [Rcon and A2s WebApi](https://github.com/hundunzhidian/RconA2sAPi)中文的WebApi协议库,基于Spring boot,仅支持A2S_INFO、A2S_PLAYER,Now Support l4d2 2213
* [SteamPS](https://github.com/hjorslev/SteamPS) Module that utilizes PowerShell as a wrapper for SteamCMD. Uses server queries in the command [Get-SteamServerInfo](https://github.com/hjorslev/SteamPS/blob/master/SteamPS/Public/Get-SteamServerInfo.ps1)
* [Mirai Tencent QQ robot](https://github.com/hundunzhidian/valvemiraibot)基于mriaiBot适配了a2s rcon的腾讯qq机器人,仅支持A2S_INFO、A2S_PLAYER,Rcon,Now Support l4d2 2213
* [Rust-GameDig](https://github.com/gamedig/rust-gamedig/) Rust library that supports the entirety of the protocol (also has the obsolete GoldSrc response).
* [SteamQueryProxy](https://github.com/gnif/SteamQueryProxy) Extremely high performance protocol proxy written in pure C for Linux (Can be used to mitigate VSE DoS attacks, supports Source & GoldSource).
* [Steam2Go](https://github.com/Svarrogh1337/Steam2Go) Golang library. Includes support for A2S, rcon and various WebAPI services.
* [ObjC Source Query](https://github.com/hugmouse/objc-sourcequery) ObjC implementation of the Source Engine Query Protocol + Valve Master Server queries.

## See also

* [Master Server Query Protocol](https://developer.valvesoftware.com/wiki/Master_Server_Query_Protocol "Master Server Query Protocol")
* [Source RCON Protocol](https://developer.valvesoftware.com/wiki/Source_RCON_Protocol "Source RCON Protocol")

Retrieved from "<https://developer.valvesoftware.com/w/index.php?title=Server_queries&oldid=523892>"

[Categories](https://developer.valvesoftware.com/wiki/Special:Categories "Special:Categories"):

* [Networking](https://developer.valvesoftware.com/wiki/Category:Networking "Category:Networking")
* [Technical](https://developer.valvesoftware.com/wiki/Category:Technical "Category:Technical")
* [Dedicated Server](https://developer.valvesoftware.com/wiki/Category:Dedicated_Server "Category:Dedicated Server")

Hidden categories:

* [Translation](https://developer.valvesoftware.com/wiki/Category:Translation "Category:Translation")
* [English](https://developer.valvesoftware.com/wiki/Category:English "Category:English")
