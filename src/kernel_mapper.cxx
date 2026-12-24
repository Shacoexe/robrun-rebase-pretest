#include <impl/include.hxx>
#include <channel/channel_protocol.hxx>

#include <cstring>
#include <cstdio>
#include <fstream>
#include <sstream>

// Mapper entry point. Legacy channel-handshake blocks are inactive.

bool callback( ULONG64* param_one, ULONG64* param_two, ULONG64 allocation_pointer, ULONG64 allocation_size )
{
	UNREFERENCED_PARAMETER( param_two );
	UNREFERENCED_PARAMETER( allocation_size );
	/* Legacy channel-handshake update is inactive. */
	return true;
};

std::wstring get_exe_directory( void );

std::wstring get_exe_directory( void )
{
	wchar_t path[ MAX_PATH ];
	GetModuleFileNameW( NULL, path, MAX_PATH );
	return std::filesystem::path( path ).parent_path( );
};

// ---------------------------------------------------------------------------
// Post-map payload scrub (session 3c)
//
// map_driver zeroes only the PE header of the mapped payload (destroy_header);
// section contents stay intact, including the static wide strings that
// identify the kernel transport: the PrefetchParameters registry path,
// "BootId", the hex digit table and the BaseNamedObjects root. A kernel
// string scan can match them against a cheat-driver signature. Every one of
// these strings is consumed while SmxChannelCreate runs (bootstrap thread,
// before the serve loop) and never again, so zeroing the mapped copies after
// DriverEntry returned cannot disturb a live payload. The file on disk and
// the local raw_image are untouched - only the kernel copy is written.
// ---------------------------------------------------------------------------

static bool scrub_wide_string( const std::vector< uint8_t >& raw_image, ULONG64 mapped_base, const wchar_t* text )
{
	const PIMAGE_NT_HEADERS64 nt_headers =
		portable_executable::get_nt_headers( const_cast< uint8_t* >( raw_image.data( ) ) );
	if ( !nt_headers )
		return false;

	std::vector< uint8_t > needle;
	needle.reserve( ( wcslen( text ) + 1 ) * sizeof( wchar_t ) );
	for ( const wchar_t* current = text; *current; ++current )
	{
		const uint16_t unit = static_cast< uint16_t >( *current );
		needle.push_back( static_cast< uint8_t >( unit & 0xFF ) );
		needle.push_back( static_cast< uint8_t >( unit >> 8 ) );
	};
	needle.push_back( 0 );
	needle.push_back( 0 );

	const uint64_t header_span = nt_headers->OptionalHeader.SizeOfHeaders;
	const auto sections = IMAGE_FIRST_SECTION( nt_headers );

	std::vector< uint8_t > zeros( needle.size( ), 0 );
	bool scrubbed = false;

	for ( size_t offset = 0; offset + needle.size( ) <= raw_image.size( ); )
	{
		if ( std::memcmp( raw_image.data( ) + offset, needle.data( ), needle.size( ) ) != 0 )
		{
			++offset;
			continue;
		};

		ULONG64 target = 0;
		if ( offset < header_span )
		{
			// Header region: the mapped copy is already zeroed by destroy_header,
			// but write anyway so a future build that keeps headers is covered.
			target = mapped_base + offset;
		}
		else
		{
			for ( DWORD i = 0; i < nt_headers->FileHeader.NumberOfSections; ++i )
			{
				const auto& section = sections[ i ];
				if ( offset >= section.PointerToRawData &&
					 offset < section.PointerToRawData + section.SizeOfRawData )
				{
					target = mapped_base + section.VirtualAddress +
						static_cast< ULONG64 >( offset - section.PointerToRawData );
					break;
				};
			};
		};

		if ( !target || !intel_driver::write_memory( target, zeros.data( ), static_cast< uint64_t >( zeros.size( ) ) ) )
		{
			MAPPER_LOG( << skCrypt( "[-] scrub: failed at image offset 0x" ) << std::hex << offset << std::dec << '\n' );
			return scrubbed;
		};

		scrubbed = true;
		MAPPER_LOG( << skCrypt( "[+] scrub: zeroed " ) << needle.size( )
				   << skCrypt( " bytes at kva 0x" ) << std::hex << target << std::dec << '\n' );
		offset += needle.size( );
	};

	return scrubbed;
};

static void scrub_mapped_payload( const std::vector< uint8_t >& raw_image, ULONG64 mapped_base )
{
	if ( !mapped_base )
		return;

	// Static wide strings of smx_drv.c that survive the header strip. All are
	// used only during channel bootstrap; order does not matter.
	static const wchar_t* targets[] = {
		L"\\Registry\\Machine\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management\\PrefetchParameters",
		L"BootId",
		L"0123456789ABCDEF",
		L"\\BaseNamedObjects\\",
	};

	for ( const wchar_t* target : targets )
		scrub_wide_string( raw_image, mapped_base, target );
};

// ---------------------------------------------------------------------------
// Payload state
// ---------------------------------------------------------------------------

// The payload publishes one channel section per boot, named from the boot id.
// Its presence is the only externally visible mark the payload makes; there is
// no device object, no DOS link and no registry value to probe.
static ULONG channel_token( ULONG boot_id )
{
	ULONG key = boot_id ^ 0x8F2A9C4BUL;
	key ^= key << 13;
	key ^= key >> 17;
	key ^= key << 5;
	return key ? key : 0xA5A5A5A5UL;
};

static ULONG read_boot_id( )
{
	DWORD value = 0;
	DWORD size = sizeof( value );
	const LSTATUS status = RegGetValueW(
		HKEY_LOCAL_MACHINE,
		L"SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Memory Management\\PrefetchParameters",
		L"BootId", RRF_RT_REG_DWORD, nullptr, &value, &size );
	return status == ERROR_SUCCESS ? (ULONG)value : 0;
};

static bool channel_present( )
{
	const ULONG boot_id = read_boot_id( );
	if ( !boot_id )
		return false;

	wchar_t name[ 64 ]{};
	swprintf_s( name, 64, skCrypt( L"Global\\%08X" ), channel_token( boot_id ) );

	const HANDLE handle = OpenFileMappingW( FILE_MAP_READ, FALSE, name );
	if ( !handle )
		return false;

	CloseHandle( handle );
	return true;
};

// A second mapping this boot is refused by the payload (section name collision),
// so the count is either zero or one.
static unsigned count_payload_instances( )
{
	return channel_present( ) ? 1u : 0u;
};

int main( int argc, char* argv[] )
{
	// Accept --auto at any argument position so scripted launches do not pause.
	// The positional driver argument is separate from this flag check.
	// Without --auto, the console may wait for user input.
	bool auto_mode = false;
	bool status_mode = false;
	bool force_mode = false;
	bool driver_only_mode = false;
	bool scan_mode = false;
	for ( int i = 1; i < argc; ++i )
	{
		if ( !argv[ i ] )
			continue;
		if ( std::strcmp( argv[ i ], skCrypt( "--auto" ) ) == 0 )
			auto_mode = true;
		else if ( std::strcmp( argv[ i ], skCrypt( "--status" ) ) == 0 )
			status_mode = true;
		else if ( std::strcmp( argv[ i ], skCrypt( "--force" ) ) == 0 )
			force_mode = true;
		else if ( std::strcmp( argv[ i ], skCrypt( "--drv" ) ) == 0 )
			driver_only_mode = true;
		else if ( std::strcmp( argv[ i ], skCrypt( "--scan" ) ) == 0 )
			scan_mode = true;
	};

	// Read-only report: answers whether it is safe to start the game right now.
	if ( status_mode )
	{
		const bool vulnerable_driver_present = intel_driver::is_running( );
		const unsigned payload_instances = count_payload_instances( );
		const bool payload_present = payload_instances != 0;

		if ( vulnerable_driver_present )
			util::log_error( skCrypt( "vulnerable driver: RESIDENT" ) );
		else
			util::log( skCrypt( "vulnerable driver: not resident" ) );

		if ( payload_present )
		{
			std::ostringstream stream;
			stream << skCrypt( "mapped payload: " ) << payload_instances << skCrypt( " instance(s) (SmxCh channel)" );
			util::log( stream.str( ) );
		}
		else
		{
			util::log( skCrypt( "mapped payload: not mapped" ) );
		};

		if ( vulnerable_driver_present )
			util::log( skCrypt( "state: reboot, then map once before starting the game" ) );
		else if ( payload_instances > 1 )
			util::log( skCrypt( "state: reboot, then map once (multiple payload instances)" ) );
		else if ( payload_present )
			util::log( skCrypt( "state: safe to start the game" ) );
		else
			util::log( skCrypt( "state: run the mapper once before starting the game" ) );

		return 0;
	};

	// Test bisecante (session 3c): load the vulnerable driver, run the same
	// trace cleanup and unload it again WITHOUT mapping any payload. If the
	// game still gets kicked at connection, the detection comes from the load
	// traces (e.g. the ci lookaside); if it connects, the payload elements
	// (pool image, serve thread, channel section) are responsible.
	if ( driver_only_mode )
	{
		if ( !NT_SUCCESS( intel_driver::load( ) ) )
		{
			util::log_error( skCrypt( "driver-only: vulnerable driver load failed" ) );
			if ( !auto_mode )
				std::cin.get( );
			return 1;
		};

		util::log( skCrypt( "driver-only: loaded, cleaning traces, unloading" ) );
		intel_driver::cache_trace_cleanup_context( );
		intel_driver::perform_load_trace_cleanup( false );

		const NTSTATUS unload_status = intel_driver::unload( );
		if ( !NT_SUCCESS( unload_status ) )
		{
			std::ostringstream stream;
			stream << skCrypt( "driver-only: unload failed (0x" ) << std::hex << unload_status << std::dec << ')' ;
			util::log_error( stream.str( ) );
		};

		if ( intel_driver::is_running( ) )
			util::log_error( skCrypt( "driver-only: still resident after unload" ) );
		else
			util::log( skCrypt( "driver-only: not resident, safe to start the game" ) );

		if ( !auto_mode )
			std::cin.get( );
		return 0;
	};

	// Session 3d evidence scan: load the vulnerable driver (fresh random name),
	// dump the ExpCov list / ci lookaside chain / MmUnloadedDrivers so entries
	// that survived an earlier --drv cleanup are identifiable by their name,
	// then clean and unload as usual. Protocol: reboot -> --drv -> --scan.
	if ( scan_mode )
	{
		if ( !NT_SUCCESS( intel_driver::load( ) ) )
		{
			util::log_error( skCrypt( "scan: vulnerable driver load failed" ) );
			if ( !auto_mode )
				std::cin.get( );
			return 1;
		};

		util::log( skCrypt( "scan: dumping load-trace structures" ) );
		intel_driver::scan_report( );

		util::log( skCrypt( "scan: cleaning traces, unloading" ) );
		intel_driver::cache_trace_cleanup_context( );
		intel_driver::perform_load_trace_cleanup( false );

		const NTSTATUS unload_status = intel_driver::unload( );
		if ( !NT_SUCCESS( unload_status ) )
		{
			std::ostringstream stream;
			stream << skCrypt( "scan: unload failed (0x" ) << std::hex << unload_status << std::dec << ')' ;
			util::log_error( stream.str( ) );
		};

		if ( intel_driver::is_running( ) )
			util::log_error( skCrypt( "scan: still resident after unload" ) );
		else
			util::log( skCrypt( "scan: not resident, safe to start the game" ) );

		if ( !auto_mode )
			std::cin.get( );
		return 0;
	};

	// Idempotent mapping: the payload stays in kernel memory until reboot, so a
	// second run would only add another instance (and another keeper thread).
	if ( !force_mode )
	{
		const unsigned payload_instances = count_payload_instances( );
		if ( payload_instances != 0 )
		{
			if ( intel_driver::is_running( ) )
				util::log_error( skCrypt( "vulnerable driver is still resident - reboot before starting the game" ) );

			std::ostringstream stream;
			stream << skCrypt( "payload already mapped (" ) << payload_instances
				   << skCrypt( " instance(s)), skipping" );
			util::log( stream.str( ) );
			util::log( skCrypt( "state: safe to start the game" ) );
			util::log( skCrypt( "this boot keeps the mapped image; for a rebuilt driver.sys reboot first" ) );
			util::log( skCrypt( "use --force to map again (adds another instance until reboot)" ) );
			if ( !auto_mode )
				std::cin.get( );
			return 0;
		};
	};

	if ( !NT_SUCCESS( intel_driver::load( ) ) )
	{
		util::log_error( skCrypt( "Vulnerable driver load failed" ) );
		if ( !auto_mode )
			std::cin.get( );
		return 1;
	};
	util::log( skCrypt( "Vulnerable driver loaded" ) );
	intel_driver::cache_trace_cleanup_context( );
	util::log( skCrypt( "Cleaning driver traces" ) );
	// The CI hook call is disabled in this build.
	// The earlier implementation patched ci.dll code and was associated with
	// CRITICAL_STRUCTURE_CORRUPTION crashes on the tested Windows build.
	intel_driver::perform_load_trace_cleanup( false );
	std::wstring driver_path;
	std::wstring local_path = get_exe_directory( ) + std::wstring( skCrypt( L"\\RobRunDriver.sys" ) );
	if ( std::filesystem::exists( local_path ) )
		driver_path = local_path;
	else
	{
		util::log_error( skCrypt( "RobRunDriver.sys is missing" ) );
		if ( !auto_mode )
			std::cin.get( );
		intel_driver::unload( );
		return 1;
	};
	std::vector< uint8_t > raw_image;
	if ( !util::read_file_to_memory( driver_path, &raw_image ) )
	{
		util::log_error( skCrypt( "Failed to read driver image" ) );
		if ( !auto_mode )
			std::cin.get( );
		intel_driver::unload( );
		return 1;
	};
	mapper::allocation_mode mode = mapper::allocation_mode::allocate_pool;
	std::uint32_t client_pid = GetCurrentProcessId( );
	/* Legacy channel target-file and handshake setup is inactive. */
	util::log( skCrypt( "Mapping kernel driver" ) );
	NTSTATUS exit_code = 0;
	const ULONG64 mapped_base = mapper::map_driver(
		raw_image.data( ),
		0, // No channel-handshake pointer is passed.
		0,
		false,
		true,
		mode,
		false,
		callback,
		&exit_code );
	if ( !mapped_base )
	{
		util::log_error( skCrypt( "map_driver failed" ) );
		if ( !auto_mode )
			std::cin.get( );
		intel_driver::unload( );
		return 1;
	};
	{
		std::ostringstream stream;
		stream << skCrypt( "DriverEntry " ) << util::ntstatus_to_string( exit_code ) << skCrypt( " (0x" ) << std::hex << exit_code << std::dec << ')';
		util::log( stream.str( ) );
    };
	/* Session-3c: scrub the payload's identifying static strings from the
	 * mapped pool copy while the vulnerable driver is still loaded (write
	 * path live) and before its own traces are cleaned / it is unloaded. */
	util::log( skCrypt( "Scrubbing mapped payload strings" ) );
	scrub_mapped_payload( raw_image, mapped_base );
	/* Legacy channel session logging is inactive. */
	util::log( skCrypt( "Cleaning driver traces" ) );
	intel_driver::cache_trace_cleanup_context( );
	intel_driver::perform_load_trace_cleanup( false );
	const NTSTATUS unload_status = intel_driver::unload( );
	if ( !NT_SUCCESS( unload_status ) )
	{
		std::ostringstream stream;
		stream << skCrypt( "Vulnerable driver unload failed (0x" ) << std::hex << unload_status << std::dec << ')';
		util::log_error( stream.str( ) );
	}
	else
		util::log( skCrypt( "Vulnerable driver unloaded" ) );
	if ( intel_driver::is_running( ) )
	{
		util::log_error( skCrypt( "Vulnerable driver is still resident" ) );
		util::log_error( skCrypt( "Do not start the game until the next reboot" ) );
	}
	else
	{
		util::log( skCrypt( "Post-map check: vulnerable driver not resident, safe to start the game" ) );
	}
	if ( !auto_mode )
		std::cin.get( );
	return 0;
};
