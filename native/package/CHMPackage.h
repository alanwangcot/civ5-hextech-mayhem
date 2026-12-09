#pragma once

namespace Database { class Connection; }

namespace ChmPackage
{
    bool Load(Database::Connection& gameDatabase);
}
